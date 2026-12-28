"""Lean server. Python standard library only, so it runs anywhere.

Routes:
  GET  /                  local simulator page, no phone number needed
  GET  /static/styles.css warm-paper editorial stylesheet
  GET  /static/app.js     simulator client script
  GET  /favicon.svg       inline-safe app icon (also served on /favicon.ico)
  GET  /health            basic health check & demo/live mode status
  GET  /catalog           live sample inventory and udhaar book snapshot
  POST /simulate          JSON in and out, same brain as the call
  POST /simulate/reset    clear one simulator session
  POST /relay             ConversationRelay JSON event test route (no paid WS needed)
  POST /voice             Twilio webhook, returns Gather TwiML
  POST /voice/handle      Twilio posts SpeechResult here, gets next TwiML
  POST /twiml             ConversationRelay TwiML when PUBLIC_BASE_URL is valid,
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

APP_DIR = Path(__file__).resolve().parent
SIMULATOR = APP_DIR / "simulator.html"
STATIC_DIR = APP_DIR / "static"
STATIC_ASSETS = {
    "/static/styles.css": (STATIC_DIR / "styles.css", "text/css; charset=utf-8"),
    "/static/app.js": (STATIC_DIR / "app.js", "text/javascript; charset=utf-8"),
}
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="8" fill="#3f5429"/>'
    '<path d="M22.4 19.6v2.2a1.5 1.5 0 0 1-1.6 1.5 14.9 14.9 0 0 1-6.5-2.3 '
    '14.6 14.6 0 0 1-4.5-4.5 14.9 14.9 0 0 1-2.3-6.5A1.5 1.5 0 0 1 9 8.4h2.2'
    'a1.5 1.5 0 0 1 1.5 1.3c.1.7.3 1.3.5 2a1.5 1.5 0 0 1-.3 1.6l-1 .9a12 12 0 '
    '0 0 4.5 4.5l.9-1a1.5 1.5 0 0 1 1.6-.3c.6.2 1.3.4 2 .5a1.5 1.5 0 0 1 1.5 '
    '1.7z" fill="none" stroke="#fffcf5" stroke-width="1.9" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

MAX_BODY_BYTES = 64 * 1024
MAX_SESSIONS = 500
JSON_TYPE = "application/json; charset=utf-8"

SHOP = Shop()
SESSIONS = {}


def session_for(key):
    clean = key or "local"
    if clean not in SESSIONS and len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    return SESSIONS.setdefault(clean, Session())


def _send(start_response, body, content_type="text/xml; charset=utf-8",
          status="200 OK", extra_headers=None):
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = [("Content-Type", content_type), ("Content-Length", str(len(data)))]
    if extra_headers:
        headers.extend(extra_headers)
    start_response(status, headers)
    return [data]


def _read_body(environ):
    raw_len = environ.get("CONTENT_LENGTH")
    if raw_len in (None, ""):
        return b""
    length = int(raw_len)
    if length < 0:
        raise ValueError("negative content length")
    if length > MAX_BODY_BYTES:
        raise OverflowError("payload too large")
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
    except OverflowError:
        return _send(start_response, json.dumps({"error": "payload too large"}),
                     JSON_TYPE, "413 Payload Too Large")
    except ValueError:
        return _send(start_response, json.dumps({"error": "invalid content-length"}),
                     JSON_TYPE, "400 Bad Request")

    if path == "/" and method == "GET":
        return _send(start_response, SIMULATOR.read_bytes(), "text/html; charset=utf-8",
                     extra_headers=[("Cache-Control", "no-cache")])

    if path in STATIC_ASSETS and method == "GET":
        asset_path, content_type = STATIC_ASSETS[path]
        if asset_path.is_file():
            return _send(start_response, asset_path.read_bytes(), content_type,
                         extra_headers=[("Cache-Control", "no-cache")])
        return _send(start_response, "not found", "text/plain", "404 Not Found")

    if path in ("/favicon.svg", "/favicon.ico") and method == "GET":
        return _send(start_response, FAVICON_SVG, "image/svg+xml",
                     extra_headers=[("Cache-Control", "public, max-age=86400")])

    if path == "/health" and method == "GET":
        base = os.environ.get("PUBLIC_BASE_URL", "").strip()
        ws = relay_ws_url(base)
        token_set = bool(os.environ.get("TWILIO_AUTH_TOKEN"))
        return _send(start_response, json.dumps({
            "ok": True,
            "demo_mode": not token_set,
            "conversation_relay_ready": bool(ws),
            "twilio_signature_enforced": token_set,
        }), JSON_TYPE)

    if path == "/catalog" and method == "GET":
        return _send(start_response, json.dumps(SHOP.catalog()), JSON_TYPE,
                     extra_headers=[("Cache-Control", "no-store")])

    if path == "/simulate" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request")
        session = session_for("sim:" + str(data.get("session", "demo")))
        reply = SHOP.reply(session, str(data.get("text", "")))
        return _send(start_response, json.dumps({
            "reply": reply, "orders": session.orders,
            "pending": session.pending}), JSON_TYPE)

    if path == "/simulate/reset" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request")
        key = str(data.get("session", "demo"))
        SESSIONS.pop("sim:" + key, None)
        SESSIONS.pop("relay:" + key, None)
        return _send(start_response, json.dumps({"ok": True, "session": key}),
                     JSON_TYPE)

    if path == "/relay" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request")
        call_key = str(data.get("callSid") or data.get("session") or "demo")
        session = session_for("relay:" + call_key)
        try:
            event_reply = relay_reply(SHOP, session, data)
        except ValueError as exc:
            return _send(start_response, json.dumps({"error": str(exc)}),
                         JSON_TYPE, "400 Bad Request")
        return _send(start_response, json.dumps({
            "event": data.get("type"),
            "response": event_reply,
            "orders": session.orders,
            "pending": session.pending,
        }), JSON_TYPE)

    if path in ("/voice", "/voice/handle", "/twiml") and method in ("GET", "POST"):
        source = environ.get("QUERY_STRING", "") if method == "GET" else raw.decode(errors="ignore")
        params = {k: v[0] for k, v in parse_qs(source).items()}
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
