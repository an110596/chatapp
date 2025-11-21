const startBtn = document.getElementById('start');
const stopBtn = document.getElementById('stop');
const statusSpan = document.getElementById('status');
const remoteAudio = document.getElementById('remoteAudio');

let pc = null;
let localStream = null;
let currentSessionId = null;

function setStatus(s){ statusSpan.textContent = s; }

startBtn.onclick = async () => {
  setStatus('requesting session...');
  startBtn.disabled = true;
  try {
    const res = await fetch('/session');
    if(!res.ok){
      const j = await res.json();
      setStatus('session error: ' + (j.detail || JSON.stringify(j)));
      startBtn.disabled = false;
      return;
    }
    const session = await res.json();
    // session should contain client_secret.value
    const ephemeral = session.client_secret?.value;
    // remember session id so we can close it later
    currentSessionId = session.id || null;
    const model = session.model || 'gpt-4o-realtime-preview';
    if(!ephemeral){
      setStatus('no ephemeral token returned');
      startBtn.disabled = false;
      return;
    }

    setStatus('getting microphone...');
    localStream = await navigator.mediaDevices.getUserMedia({ audio: true });

    pc = new RTCPeerConnection();

    // play remote audio
    pc.ontrack = (evt) => {
      remoteAudio.srcObject = evt.streams[0];
    };

    // add local audio
    for (const track of localStream.getTracks()) {
      pc.addTrack(track, localStream);
    }

    setStatus('creating offer...');
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);

    setStatus('sending offer to OpenAI Realtime...');
    const url = `https://api.openai.com/v1/realtime?model=${encodeURIComponent(model)}`;
    const sdpRes = await fetch(url, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${ephemeral}`,
        'Content-Type': 'application/sdp'
      },
      body: offer.sdp
    });

    if(!sdpRes.ok){
      const txt = await sdpRes.text();
      setStatus('realtime offer failed: ' + txt);
      startBtn.disabled = false;
      return;
    }

    const answerSdp = await sdpRes.text();
    await pc.setRemoteDescription({ type: 'answer', sdp: answerSdp });

    setStatus('connected');
    stopBtn.disabled = false;
  } catch (e) {
    setStatus('error: ' + e);
    startBtn.disabled = false;
  }
};

stopBtn.onclick = () => {
  (async () => {
    if(pc){
      pc.getSenders().forEach(s => { try { s.track?.stop(); } catch{} });
      pc.close();
      pc = null;
    }
    if(localStream){
      localStream.getTracks().forEach(t => t.stop());
      localStream = null;
    }

    // Inform server to delete the OpenAI session
    if(currentSessionId){
      try {
        const resp = await fetch('/session/close', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: currentSessionId })
        });
        if(!resp.ok){
          console.warn('session close failed', await resp.text());
        } else {
          console.log('session closed successfully');
        }
      } catch (e) {
        console.warn('session close error', e);
      }
      currentSessionId = null;
    }

    setStatus('idle');
    startBtn.disabled = false;
    stopBtn.disabled = true;
  })();
};
