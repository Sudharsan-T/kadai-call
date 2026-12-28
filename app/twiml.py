"""TwiML builders, ConversationRelay helpers, and Twilio signature check.

Two call routes share one shop brain:
1. Gather route. Twilio listens, posts SpeechResult to /voice/handle.
   Works over plain HTTPS webhooks. This is the safe demo route.
2. ConversationRelay route. Twilio opens a WebSocket and streams caller
   words as JSON. Smoother talk. Needs a public wss address.
"""
import base64
import hashlib
import hmac
from urllib.parse import urlparse
from xml.sax.saxutils import escape, quoteattr

from .shop import GREETING, ITEMS

HINTS = ", ".join(sorted({a for v in ITEMS.values() for a in v[3]})) + \
    ", udhaar, kadan, bakaya, venum, chahiye, irukka, hai kya, confirm"

_WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_DTMF_MENU = {
    "1": "What do you want to order? Say the item and quantity.",
    "2": "Which item stock should I check?",
    "3": "Whose udhaar should I check? Please say the name.",
}
CALL_STATUSES = (
    "queued",
    "initiated",
    "ringing",
    "in-progress",
    "completed",
    "busy",
    "failed",
    "no-answer",
    "canceled",
)
WEBHOOK_FLOW = (
    {"step": "1", "route": "POST /voice", "kind": "TwiML", "role": "Initial en-IN Gather prompt"},
    {"step": "2", "route": "POST /voice/handle", "kind": "TwiML", "role": "SpeechResult turn loop"},
    {"step": "3", "route": "POST /twiml", "kind": "TwiML", "role": "ConversationRelay WS (or Gather fallback)"},
    {"step": "4", "route": "POST /relay", "kind": "JSON", "role": "ConversationRelay event simulator (setup/prompt/dtmf/error)"},
    {"step": "5", "route": "POST /voice/status", "kind": "Callback", "role": "Twilio call lifecycle status callback"},
)


def _say(text):
    return f'<Say language="en-IN">{escape(text)}</Say>'


def gather_twiml(prompt, action="/voice/handle"):
    """Ask one question and listen for speech."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response>'
        f'<Gather input="speech" action={quoteattr(action)} method="POST" '
        f'speechTimeout="auto" language="en-IN" hints={quoteattr(HINTS)} '
        'actionOnEmptyResult="true">'
        f"{_say(prompt)}</Gather>"
        f"{_say('I could not hear you. Please call again.')}</Response>"
    )


def welcome_twiml():
    return gather_twiml(GREETING["en"])


def hangup_twiml(text):
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            f"{_say(text)}<Hangup/></Response>")


def relay_ws_url(public_base_url, path="/ws"):
    """Convert an http(s)/ws(s) base URL to a safe WebSocket URL, or None."""
    orig = public_base_url or ""
    if any(ch in orig for ch in ("\r", "\n", "\t")) or any(ord(ch) < 0x20 for ch in orig):
        return None
    raw = orig.strip().rstrip("/")
    if not raw or any(ch.isspace() for ch in raw):
        return None
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https", "ws", "wss") or not parsed.netloc:
        return None
    if "@" in parsed.netloc:
        return None
    ws_scheme = "wss" if parsed.scheme in ("https", "wss") else "ws"
    clean_path = "/" + path.lstrip("/")
    return f"{ws_scheme}://{parsed.netloc}{parsed.path.rstrip('/')}{clean_path}"


def ws_accept_key(client_key):
    """Compute RFC 6455 Sec-WebSocket-Accept header value."""
    key = (client_key or "").strip()
    if not key:
        raise ValueError("missing Sec-WebSocket-Key")
    digest = hashlib.sha1((key + _WS_MAGIC).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def conversation_relay_twiml(ws_url, greeting=None):
    """TwiML that hands the call to ConversationRelay over WebSocket."""
    orig = ws_url or ""
    if any(ch in orig for ch in ("\r", "\n", "\t")) or any(ord(ch) < 0x20 for ch in orig):
        raise ValueError("ConversationRelay url contains invalid control characters")
    clean = orig.strip()
    if any(ch.isspace() for ch in clean):
        raise ValueError("ConversationRelay url contains invalid whitespace")
    parsed = urlparse(clean)
    if parsed.scheme not in ("ws", "wss") or not parsed.netloc or "@" in parsed.netloc:
        raise ValueError("ConversationRelay url must start with ws:// or wss://")
    greeting = greeting or GREETING["en"]
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
        f'<ConversationRelay url={quoteattr(clean)} '
        f'welcomeGreeting={quoteattr(greeting)} language="en-IN" />'
        "</Connect></Response>"
    )


def relay_reply(shop, session, message):
    """One ConversationRelay JSON message in, one reply dict or None out.

    Twilio sends setup first, then prompt with voicePrompt for each caller
    line, dtmf for keypad presses, interrupt when the caller talks over the
    agent, and error on stream failures. We answer prompts and keypad presses
    with text tokens that Twilio speaks.
    """
    if not isinstance(message, dict):
        raise ValueError("relay message must be a JSON object")
    kind = message.get("type")
    if not kind:
        raise ValueError("relay message missing type")
    if kind == "prompt":
        prompt_text = str(message.get("voicePrompt") or "").strip()
        if not prompt_text:
            return {
                "type": "text",
                "token": "I could not hear that. Please say your order, stock, or udhaar question.",
                "last": True,
            }
        text = shop.reply(session, prompt_text)
        return {"type": "text", "token": text, "last": True}
    if kind == "dtmf":
        digit = str(message.get("digit", "")).strip()
        if digit in _DTMF_MENU:
            if digit == "3":
                session.awaiting_name = True
            return {"type": "text", "last": True, "token": _DTMF_MENU[digit]}
        return {
            "type": "text",
            "last": True,
            "token": "Press 1 to order, 2 for stock, or 3 for udhaar.",
        }
    if kind == "error":
        return {
            "type": "text",
            "last": True,
            "token": "Sorry, there was a call stream error. Please repeat that.",
        }
    return None  # setup, interrupt and anything else need no spoken reply


def valid_twilio_signature(auth_token, url, params, signature):
    """Twilio signs webhook posts with HMAC SHA1 of url plus sorted params."""
    if not auth_token or not signature:
        return False
    data = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(expected, signature)
