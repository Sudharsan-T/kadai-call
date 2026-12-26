"""Lean server. Python standard library only, so it runs anywhere.

Routes:
  GET  /              local simulator page, no phone number needed
  POST /simulate      JSON in and out, same brain as the call
  POST /voice         Twilio webhook, returns Gather TwiML
  POST /voice/handle  Twilio posts SpeechResult here, gets next TwiML
  POST /twiml         ConversationRelay TwiML when PUBLIC_BASE_URL is set,
                      else the Gather route so the call still works

Run: python3 -m app.server   then open http://localhost:8000
"""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs

from .shop import Session, Shop
from .twiml import (conversation_relay_twiml, gather_twiml,
                    valid_twilio_signature, welcome_twiml)

SHOP = Shop()
SESSIONS = {}
SIMULATOR = Path(__file__).with_name("simulator.html")


def session_for(key):
    return SESSIONS.setdefault(key or "local", Session())


def _send(start_response, body, content_type="text/xml; charset=utf-8", status="200 OK"):
    data = body.encode() if isinstance(body, str) else body
    start_response(status, [("Content-Type", content_type),
                            ("Content-Length", str(len(data)))])
    return [data]


def application(environ, start_response):
    path, method = environ.get("PATH_INFO", "/"), environ.get("REQUEST_METHOD", "GET")
    length = int(environ.get("CONTENT_LENGTH") or 0)
    raw = environ["wsgi.input"].read(length) if length else b""

    if path == "/" and method == "GET":
        return _send(start_response, SIMULATOR.read_bytes(), "text/html; charset=utf-8")

    if path == "/health":
        return _send(start_response, json.dumps({"ok": True}), "application/json")

    if path == "/simulate" and method == "POST":
        try:
            data = json.loads(raw or b"{}")
            if not isinstance(data, dict):
                raise ValueError("body must be a JSON object")
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         "application/json", "400 Bad Request")
        session = session_for("sim:" + str(data.get("session", "demo")))
        reply = SHOP.reply(session, str(data.get("text", "")))
        return _send(start_response, json.dumps({
            "reply": reply, "orders": session.orders,
            "pending": session.pending}), "application/json")

    if path in ("/voice", "/voice/handle", "/twiml") and method in ("GET", "POST"):
        params = {k: v[0] for k, v in parse_qs(raw.decode(errors="ignore")).items()}
        token = os.environ.get("TWILIO_AUTH_TOKEN", "")
        if token:  # only enforce when a real account token is configured
            base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
            url = base + path
            sig = environ.get("HTTP_X_TWILIO_SIGNATURE", "")
            if not valid_twilio_signature(token, url, params, sig):
                return _send(start_response, "bad signature", "text/plain", "403 Forbidden")
        session = session_for("call:" + params.get("CallSid", "local"))
        if path == "/voice":
            return _send(start_response, welcome_twiml())
        if path == "/twiml":
            base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
            if base:
                ws = base.replace("https://", "wss://").replace("http://", "ws://") + "/ws"
                return _send(start_response, conversation_relay_twiml(ws))
            return _send(start_response, welcome_twiml())
        speech = params.get("SpeechResult", "")
        reply = SHOP.reply(session, speech) if speech else \
            "I could not hear that. Please say it again."
        return _send(start_response, gather_twiml(reply))

    return _send(start_response, "not found", "text/plain", "404 Not Found")


def main():
    from wsgiref.simple_server import make_server
    port = int(os.environ.get("PORT", "8000"))
    print(f"Shop voice demo on http://localhost:{port}")
    make_server("0.0.0.0", port, application).serve_forever()


if __name__ == "__main__":
    main()
