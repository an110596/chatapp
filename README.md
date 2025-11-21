Realtime Voice Chat PoC

Usage (local PoC)

1. Create a virtualenv and install requirements:
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt

2. Set environment variable `OPENAI_API_KEY` to your API key.

3. Run the server:
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

4. Open `http://localhost:8000/static/index.html` in a browser.

Notes
- This is a PoC. The server endpoint `/session` calls OpenAI's
  `POST /v1/realtime/sessions` and returns the ephemeral `client_secret` to the
  browser. The browser then does the WebRTC SDP exchange directly with
  OpenAI using the ephemeral key.
- Do not commit your `OPENAI_API_KEY` to source control.
- You can adjust the assistant persona by setting a system prompt. Either
  set `SYSTEM_PROMPT="..."` in the environment (recommended for short
  prompts) or point `SYSTEM_PROMPT_FILE` to a UTF-8 text file that contains
  the prompt. If neither is provided, a child-friendly babysitter prompt is
  used by default.
