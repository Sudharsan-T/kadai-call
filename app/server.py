"""Lean server. Python standard library only, so it runs anywhere.

Routes:
  GET  /                  local simulator page, no phone number needed
  GET  /static/styles.css warm-paper editorial stylesheet
  GET  /static/app.js     simulator client script
  GET  /favicon.svg       inline-safe app icon (also served on /favicon.ico)
  GET  /health            basic health check & demo/live mode status
  GET  /catalog           live sample inventory and udhaar book snapshot
  GET  /twilio/trace      read-only TwiML, webhook flow, status events & MOCK/LIVE state
  POST /simulate          JSON in and out, same brain as the call
  POST /simulate/reset    clear one simulator session
  POST /relay             ConversationRelay JSON event test route (no paid WS needed)
  POST /voice             Twilio webhook, returns Gather TwiML
  POST /voice/handle      Twilio posts SpeechResult here, gets next TwiML
  POST /voice/status      Twilio call status callback webhook (form or JSON in mock mode)
  POST /twiml             ConversationRelay TwiML when PUBLIC_BASE_URL is valid,
                          else the Gather route so the call still works

Run: python3 -m app.server   then open http://localhost:8000
"""
import json
import os
import re
import sys
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .shop import Session, Shop, is_goodbye
from .twiml import (CALL_STATUSES, WEBHOOK_FLOW, conversation_relay_twiml,
                    gather_twiml, hangup_twiml, relay_reply, relay_ws_url,
                    valid_twilio_signature, welcome_twiml)

APP_DIR = Path(__file__).resolve().parent
SIMULATOR = APP_DIR / "simulator.html"
STATIC_DIR = APP_DIR / "static"
STATIC_ASSETS = {
    "/static/styles.css": (STATIC_DIR / "styles.css", "text/css; charset=utf-8"),
    "/static/app.js": (STATIC_DIR / "app.js", "text/javascript; charset=utf-8"),
}
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect x="1.5" y="1.5" width="29" height="29" rx="8" fill="#ffe866" stroke="#111111" stroke-width="2.5"/>'
    '<path d="M21.4 19.2v2a1.4 1.4 0 0 1-1.5 1.4 13.5 13.5 0 0 1-5.9-2.1 '
    '13.3 13.3 0 0 1-4.1-4.1 13.5 13.5 0 0 1-2.1-5.9A1.4 1.4 0 0 1 9.2 9h2'
    'a1.4 1.4 0 0 1 1.4 1.2c.1.6.2 1.2.4 1.8a1.4 1.4 0 0 1-.3 1.5l-.9.8a11 11 0 '
    '0 0 4.1 4.1l.8-.9a1.4 1.4 0 0 1 1.5-.3c.6.2 1.2.3 1.8.4a1.4 1.4 0 0 1 1.4 '
    '1.6z" fill="none" stroke="#111111" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

MAX_BODY_BYTES = 64 * 1024
MAX_SESSIONS = 500
MAX_STATUS_EVENTS = 50
MAX_ID_LEN = 80
MAX_TEXT_LEN = 1000
RATE_LIMIT_WINDOW_SEC = 60
RATE_LIMIT_DEFAULT_MAX = 120
MAX_RATE_KEYS = 2000
PREVIEW_WS_URL = "wss://your-host.example/ws"
JSON_TYPE = "application/json; charset=utf-8"

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)

RATE_LIMITED_PATHS = frozenset({
    "/catalog",
    "/twilio/trace",
    "/simulate",
    "/simulate/reset",
    "/relay",
    "/voice",
    "/voice/handle",
    "/voice/status",
    "/twiml",
})

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")
_DURATION_RE = re.compile(r"^\d{1,7}(?:\.\d{1,3})?$")

SHOP = Shop()
SESSIONS = {}
STATUS_EVENTS = []
LAST_HANDLE_TWIML = ""
_STATE_LOCK = threading.Lock()
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS = {}


def _clean_id(value, default="local"):
    raw = _CTRL_RE.sub("", str(value or "")).strip()
    if not raw:
        return default
    return raw[:MAX_ID_LEN]


def _clean_text(value):
    raw = str(value or "")
    return raw[:MAX_TEXT_LEN]


def _mask_sid(call_sid):
    if len(call_sid) <= 6:
        return "***"
    return "***" + call_sid[-6:]


def _allowed_origins():
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    return {item.strip().rstrip("/") for item in raw.split(",") if item.strip()}


def _is_https_request(environ):
    if (environ.get("wsgi.url_scheme") or "").lower() == "https":
        return True
    if (environ.get("HTTP_X_FORWARDED_PROTO") or "").split(",")[0].strip().lower() == "https":
        return True
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().lower()
    return base.startswith("https://")


def _security_headers(environ):
    headers = [
        ("Content-Security-Policy", CSP_POLICY),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
        ("Cross-Origin-Opener-Policy", "same-origin"),
        ("Cross-Origin-Resource-Policy", "same-origin"),
    ]
    if _is_https_request(environ):
        headers.append(("Strict-Transport-Security", "max-age=31536000; includeSubDomains"))
    return headers


def _cors_headers(environ):
    origin = (environ.get("HTTP_ORIGIN") or "").strip().rstrip("/")
    if not origin:
        return []
    allowed = _allowed_origins()
    if origin in allowed:
        return [
            ("Access-Control-Allow-Origin", origin),
            ("Vary", "Origin"),
            ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
            ("Access-Control-Allow-Headers", "Content-Type, X-Twilio-Signature"),
            ("Access-Control-Max-Age", "600"),
        ]
    return []


def _rate_limit_max():
    raw = os.environ.get("RATE_LIMIT_MAX", "").strip()
    if raw.isdigit():
        return max(1, int(raw))
    return RATE_LIMIT_DEFAULT_MAX


def _client_ip(environ):
    if os.environ.get("TRUST_PROXY", "").strip() == "1":
        forwarded = (environ.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
        if forwarded:
            return _clean_id(forwarded, default="local")
    return _clean_id(environ.get("REMOTE_ADDR") or "local", default="local")


def _check_rate_limit(key, max_requests=None, window_sec=RATE_LIMIT_WINDOW_SEC, now=None):
    """Return (allowed, retry_after_seconds)."""
    limit = _rate_limit_max() if max_requests is None else max(1, int(max_requests))
    ts = time.monotonic() if now is None else now
    cutoff = ts - window_sec
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS.get(key)
        if bucket is None:
            if len(_RATE_BUCKETS) >= MAX_RATE_KEYS:
                _RATE_BUCKETS.pop(next(iter(_RATE_BUCKETS)))
            bucket = deque()
            _RATE_BUCKETS[key] = bucket
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_sec - (ts - bucket[0])) + 1)
            return False, retry_after
        bucket.append(ts)
        return True, 0


def reset_rate_limits():
    """Clear in-memory rate limit buckets (used by tests)."""
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


def _record_status(call_sid, status, source, duration=""):
    mode = "LIVE" if os.environ.get("TWILIO_AUTH_TOKEN") else "MOCK"
    entry = {
        "call_sid": call_sid,
        "status": status,
        "mode": mode,
        "source": source,
    }
    clean_dur = str(duration or "").strip()
    if clean_dur and _DURATION_RE.match(clean_dur):
        entry["duration"] = clean_dur
    STATUS_EVENTS.append(entry)
    if len(STATUS_EVENTS) > MAX_STATUS_EVENTS:
        del STATUS_EVENTS[:-MAX_STATUS_EVENTS]
    return entry


def _verify_twilio_request(environ, method, path, params):
    """Return True if signature check passes or no auth token is set.

    Fails closed when TWILIO_AUTH_TOKEN is configured without a valid PUBLIC_BASE_URL.
    """
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if not token:
        return True
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    parsed = urlparse(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    qs = environ.get("QUERY_STRING", "")
    if method == "GET":
        url = f"{base}{path}?{qs}" if qs else f"{base}{path}"
        sig_params = {}
    else:
        url = base + path
        sig_params = params
    sig = environ.get("HTTP_X_TWILIO_SIGNATURE", "")
    return valid_twilio_signature(token, url, sig_params, sig)


def session_for(key):
    clean = _clean_id(key, default="local")
    if clean not in SESSIONS and len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    return SESSIONS.setdefault(clean, Session())


def _send(start_response, body, content_type="text/xml; charset=utf-8",
          status="200 OK", extra_headers=None, environ=None):
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = [
        ("Content-Type", content_type),
        ("Content-Length", str(len(data))),
    ]
    if environ is not None:
        headers.extend(_security_headers(environ))
        headers.extend(_cors_headers(environ))
    else:
        headers.extend(_security_headers({}))
    if extra_headers:
        headers.extend(extra_headers)
    start_response(status, headers)
    if environ is not None and environ.get("REQUEST_METHOD") == "HEAD":
        return [b""]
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


def _dispatch(environ, start_response):
    global LAST_HANDLE_TWIML
    path, method = environ.get("PATH_INFO", "/"), environ.get("REQUEST_METHOD", "GET")

    if method == "OPTIONS":
        origin = (environ.get("HTTP_ORIGIN") or "").strip().rstrip("/")
        if origin and origin in _allowed_origins():
            return _send(start_response, b"", "text/plain; charset=utf-8", "204 No Content", environ=environ)
        return _send(start_response, json.dumps({"error": "origin not allowed"}),
                     JSON_TYPE, "403 Forbidden", environ=environ)

    if path in RATE_LIMITED_PATHS:
        bucket = "webhook" if path in ("/voice", "/voice/handle", "/voice/status", "/twiml") else "api"
        allowed, retry_after = _check_rate_limit(f"{_client_ip(environ)}:{bucket}")
        if not allowed:
            return _send(
                start_response,
                json.dumps({"error": "rate limit exceeded", "retry_after": retry_after}),
                JSON_TYPE,
                "429 Too Many Requests",
                extra_headers=[("Retry-After", str(retry_after))],
                environ=environ,
            )

    try:
        raw = _read_body(environ)
    except OverflowError:
        return _send(start_response, json.dumps({"error": "payload too large"}),
                     JSON_TYPE, "413 Payload Too Large", environ=environ)
    except ValueError:
        return _send(start_response, json.dumps({"error": "invalid content-length"}),
                     JSON_TYPE, "400 Bad Request", environ=environ)

    is_read = method in ("GET", "HEAD")

    if path == "/" and is_read:
        return _send(start_response, SIMULATOR.read_bytes(), "text/html; charset=utf-8",
                     extra_headers=[("Cache-Control", "no-cache")], environ=environ)

    if path in STATIC_ASSETS and is_read:
        asset_path, content_type = STATIC_ASSETS[path]
        if asset_path.is_file():
            return _send(start_response, asset_path.read_bytes(), content_type,
                         extra_headers=[("Cache-Control", "no-cache")], environ=environ)
        return _send(start_response, "not found", "text/plain", "404 Not Found", environ=environ)

    if path in ("/favicon.svg", "/favicon.ico") and is_read:
        return _send(start_response, FAVICON_SVG, "image/svg+xml",
                     extra_headers=[("Cache-Control", "public, max-age=86400")], environ=environ)

    if path == "/health" and is_read:
        base = os.environ.get("PUBLIC_BASE_URL", "").strip()
        ws = relay_ws_url(base)
        token_set = bool(os.environ.get("TWILIO_AUTH_TOKEN"))
        return _send(start_response, json.dumps({
            "ok": True,
            "mode": "LIVE" if token_set else "MOCK",
            "demo_mode": not token_set,
            "live_calls_placed": False,
            "conversation_relay_ready": bool(ws),
            "twilio_signature_enforced": token_set,
        }), JSON_TYPE, environ=environ)

    if path == "/catalog" and is_read:
        with _STATE_LOCK:
            snap = SHOP.catalog()
        return _send(start_response, json.dumps(snap), JSON_TYPE,
                     extra_headers=[("Cache-Control", "no-store")], environ=environ)

    if path == "/twilio/trace" and is_read:
        base = os.environ.get("PUBLIC_BASE_URL", "").strip()
        ws = relay_ws_url(base)
        token_set = bool(os.environ.get("TWILIO_AUTH_TOKEN"))
        qs = parse_qs(environ.get("QUERY_STRING", ""))
        filter_sid = _clean_id(qs.get("callSid", [""])[0], default="")
        with _STATE_LOCK:
            events = []
            for ev in STATUS_EVENTS:
                if filter_sid and ev["call_sid"] != filter_sid:
                    continue
                if token_set and not filter_sid:
                    events.append({**ev, "call_sid": _mask_sid(ev["call_sid"])})
                else:
                    events.append(ev)
            last_handle = "" if token_set else LAST_HANDLE_TWIML
        relay_url = ws or PREVIEW_WS_URL
        return _send(start_response, json.dumps({
            "mode": "LIVE" if token_set else "MOCK",
            "live_calls_placed": False,
            "signature_enforced": token_set,
            "public_base_url_configured": bool(ws),
            "conversation_relay_ready": bool(ws),
            "gather_twiml": welcome_twiml(),
            "last_handle_twiml": last_handle,
            "gather_twiml_live_redacted": token_set,
            "relay_twiml": conversation_relay_twiml(relay_url),
            "relay_twiml_preview_only": not bool(ws),
            "relay_ws_url": relay_url,
            "webhook_flow": list(WEBHOOK_FLOW),
            "status_events": events[-20:],
        }), JSON_TYPE, extra_headers=[("Cache-Control", "no-store")], environ=environ)

    if path == "/simulate" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError, RecursionError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request", environ=environ)
        with _STATE_LOCK:
            session = session_for("sim:" + _clean_id(data.get("session"), default="demo"))
            reply = SHOP.reply(session, _clean_text(data.get("text", "")))
            orders = list(session.orders)
            pending = dict(session.pending)
        return _send(start_response, json.dumps({
            "reply": reply, "orders": orders,
            "pending": pending}), JSON_TYPE, environ=environ)

    if path == "/simulate/reset" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError, RecursionError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request", environ=environ)
        key = _clean_id(data.get("session"), default="demo")
        token_set = bool(os.environ.get("TWILIO_AUTH_TOKEN"))
        wants_restock = bool(data.get("restock")) and not token_set
        with _STATE_LOCK:
            SESSIONS.pop("sim:" + key, None)
            SESSIONS.pop("relay:" + key, None)
            STATUS_EVENTS[:] = [
                e for e in STATUS_EVENTS
                if not (e["call_sid"] == key and e.get("source") == "mock-local")
            ]
            if wants_restock:
                SHOP.reset_demo_state()
        return _send(start_response, json.dumps({
            "ok": True,
            "session": key,
            "restocked": wants_restock,
        }), JSON_TYPE, environ=environ)

    if path == "/relay" and method == "POST":
        try:
            data = _read_json(raw)
        except (json.JSONDecodeError, ValueError, RecursionError):
            return _send(start_response, json.dumps({"error": "bad json"}),
                         JSON_TYPE, "400 Bad Request", environ=environ)
        call_key = _clean_id(data.get("callSid") or data.get("session"), default="demo")
        if isinstance(data.get("voicePrompt"), str):
            data["voicePrompt"] = _clean_text(data["voicePrompt"])
        with _STATE_LOCK:
            session = session_for("relay:" + call_key)
            try:
                event_reply = relay_reply(SHOP, session, data)
            except ValueError as exc:
                return _send(start_response, json.dumps({"error": str(exc)}),
                             JSON_TYPE, "400 Bad Request", environ=environ)
            orders = list(session.orders)
            pending = dict(session.pending)
        return _send(start_response, json.dumps({
            "event": data.get("type"),
            "response": event_reply,
            "orders": orders,
            "pending": pending,
        }), JSON_TYPE, environ=environ)

    if path in ("/voice", "/voice/handle", "/voice/status", "/twiml") and method in ("GET", "POST"):
        ctype = environ.get("CONTENT_TYPE", "")
        token_set = bool(os.environ.get("TWILIO_AUTH_TOKEN"))
        if path == "/voice/status" and method == "POST" and not token_set and (
            "application/json" in ctype or raw.lstrip().startswith(b"{")
        ):
            try:
                params = _read_json(raw)
            except (json.JSONDecodeError, ValueError, RecursionError):
                return _send(start_response, json.dumps({"error": "bad json"}),
                             JSON_TYPE, "400 Bad Request", environ=environ)
        else:
            source = environ.get("QUERY_STRING", "") if method == "GET" else raw.decode(errors="ignore")
            params = {k: v[0] for k, v in parse_qs(source, keep_blank_values=True).items()}
        if not _verify_twilio_request(environ, method, path, params):
            return _send(start_response, "bad signature", "text/plain", "403 Forbidden", environ=environ)
        call_sid = _clean_id(params.get("CallSid"), default="local")
        if path == "/voice/status":
            status_val = str(params.get("CallStatus") or "").strip().lower()
            if status_val not in CALL_STATUSES:
                return _send(start_response, json.dumps({
                    "error": "invalid CallStatus",
                    "allowed": list(CALL_STATUSES),
                }), JSON_TYPE, "400 Bad Request", environ=environ)
            duration = params.get("CallDuration", "")
            with _STATE_LOCK:
                entry = _record_status(
                    call_sid,
                    status_val,
                    "twilio-signed" if token_set else "mock-local",
                    duration=duration,
                )
                matching = [e for e in STATUS_EVENTS if e["call_sid"] == call_sid]
            return _send(start_response, json.dumps({
                "ok": True,
                "call_sid": call_sid,
                "status": entry["status"],
                "mode": entry["mode"],
                "source": entry["source"],
                "events": matching[-20:],
            }), JSON_TYPE, environ=environ)
        if path == "/voice":
            return _send(start_response, welcome_twiml(), environ=environ)
        if path == "/twiml":
            ws = relay_ws_url(os.environ.get("PUBLIC_BASE_URL", ""))
            if ws:
                return _send(start_response, conversation_relay_twiml(ws), environ=environ)
            return _send(start_response, welcome_twiml(), environ=environ)
        speech = _clean_text(params.get("SpeechResult", ""))
        with _STATE_LOCK:
            session = session_for("call:" + call_sid)
            if speech:
                reply = SHOP.reply(session, speech)
                xml_out = hangup_twiml(reply) if is_goodbye(speech) else gather_twiml(reply)
            else:
                xml_out = gather_twiml("I could not hear that. Please say it again.")
            LAST_HANDLE_TWIML = xml_out
        return _send(start_response, xml_out, environ=environ)

    return _send(start_response, "not found", "text/plain", "404 Not Found", environ=environ)


def application(environ, start_response):
    try:
        return _dispatch(environ, start_response)
    except Exception as exc:
        print(f"Unhandled error: {type(exc).__name__}", file=sys.stderr)
        return _send(
            start_response,
            json.dumps({"error": "internal server error"}),
            JSON_TYPE,
            "500 Internal Server Error",
            environ=environ,
        )


def main():
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

    class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    class QuietHandler(WSGIRequestHandler):
        server_version = "kadai-call"
        sys_version = ""

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Shop voice demo on http://{host}:{port}")
    make_server(
        host,
        port,
        application,
        server_class=ThreadingWSGIServer,
        handler_class=QuietHandler,
    ).serve_forever()


if __name__ == "__main__":
    main()
