"""Lean server. Python standard library only, so it runs anywhere.

Routes:
  GET  /               local simulator page, no phone number needed
  GET  /health         basic health check
  POST /simulate       JSON in and out, same brain as the call
  POST /simulate/reset clear one simulator session
  POST /relay          ConversationRelay JSON event test route (no paid WS needed)
  POST /voice          Twilio webhook, returns Gather TwiML
  POST /voice/handle   Twilio posts SpeechResult here, gets next TwiML
  POST /twiml          ConversationRelay TwiML when PUBLIC_BASE_URL is valid,
                       else the Gather route so the call still works

Run: python3 -m app.server   then open http://localhost:8000
"""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs

from .shop import Session, Shop
from .twiml import (conversation_relay_twiml, gather_twiml, relay_reply,
                    relay_ws_url, valid_twilio_signature, welcome_twiml)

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


def _read_body(environ):
    raw_len = environ.get("CONTENT_LENGTH")
    if raw_len in (None, ""):
        return b""
    length = int(raw_len)
    if length < 0:
        raise ValueError("negative content length")
    return environ["wsgi.input"].read(length) if length else b""


def _read_json(raw):
    data = json.loads(raw or b"{}")
    if not isinstance(data, dict):
        raise ValueError("body must be a JSON object")
    return data


def application(environ, start_response):
    path, method = environ.get("PATH_INFO", "/"), environ.get("REQUEST_METHOD", "GET")
    try:
        raw = _read_body(environ)
    except ValueError:
        return _send(start_response, json.dumps({"error": "invalid content-length"}),
                     "application/json", "400 Bad Request")

    if path == "/" and method == "GET":
        return _send(start_response, SIMULATOR.read_bytes(), "text/html; charset=utf-8")

    if path == "/health" and method == "GET":
        base = os.environ.get("PUBLIC_BASE_URL", "").strip()
        ws = relay_ws_url(base)
        return _send(start_response, json.dumps({
            "ok": True,
            "conversation_relay_ready": bool(ws),
            "twilio_signature_enforced": bool(os.environ.get("TWILIO_AUTH_TOKEN")),
        }), "application/json")

    if path == "/simulate" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         "application/json", "400 Bad Request")
        session = session_for("sim:" + str(data.get("session", "demo")))
        reply = SHOP.reply(session, str(data.get("text", "")))
        return _send(start_response, json.dumps({
            "reply": reply, "orders": session.orders,
            "pending": session.pending}), "application/json")

    if path == "/simulate/reset" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         "application/json", "400 Bad Request")
        key = str(data.get("session", "demo"))
        SESSIONS.pop("sim:" + key, None)
        SESSIONS.pop("relay:" + key, None)
        return _send(start_response, json.dumps({"ok": True, "session": key}),
                     "application/json")

    if path == "/relay" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         "application/json", "400 Bad Request")
        call_key = str(data.get("callSid") or data.get("session") or "demo")
        session = session_for("relay:" + call_key)
        try:
            event_reply = relay_reply(SHOP, session, data)
        except ValueError as exc:
            return _send(start_response, json.dumps({"error": str(exc)}),
                         "application/json", "400 Bad Request")
        return _send(start_response, json.dumps({
            "event": data.get("type"),
            "response": event_reply,
            "orders": session.orders,
            "pending": session.pending,
        }), "application/json")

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
            ws = relay_ws_url(os.environ.get("PUBLIC_BASE_URL", ""))
            if ws:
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
