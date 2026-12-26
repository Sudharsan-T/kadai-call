"""TwiML builders and Twilio request signature check.

Two call routes share one shop brain:
1. Gather route. Twilio listens, posts SpeechResult to /voice/handle.
   Works over plain HTTPS webhooks. This is the safe demo route.
2. ConversationRelay route. Twilio opens a WebSocket and streams caller
   words as JSON. Smoother talk. Needs a public wss address.
"""
import base64
import hashlib
import hmac
from xml.sax.saxutils import escape, quoteattr

from .shop import GREETING, ITEMS

HINTS = ", ".join(sorted({a for v in ITEMS.values() for a in v[3]})) + \
    ", udhaar, kadan, bakaya, venum, chahiye, irukka, hai kya, confirm"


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


def conversation_relay_twiml(ws_url, greeting=None):
    """TwiML that hands the call to ConversationRelay over WebSocket."""
    greeting = greeting or GREETING["en"]
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
        f'<ConversationRelay url={quoteattr(ws_url)} '
        f'welcomeGreeting={quoteattr(greeting)} language="en-IN" />'
        "</Connect></Response>"
    )


def relay_reply(shop, session, message):
    """One ConversationRelay JSON message in, one reply dict or None out.

    Twilio sends setup first, then prompt with voicePrompt for each caller
    line, and interrupt when the caller talks over the agent. We answer a
    prompt with a text token that Twilio speaks.
    """
    kind = message.get("type")
    if kind == "prompt":
        text = shop.reply(session, message.get("voicePrompt", ""))
        return {"type": "text", "token": text, "last": True}
    if kind == "dtmf":
        digit = str(message.get("digit", ""))
        menu = {"1": "What do you want to order? Say the item and quantity.",
                "2": "Which item stock should I check?",
                "3": "Whose udhaar should I check? Please say the name."}
        if digit in menu:
            if digit == "3":
                session.awaiting_name = True
            return {"type": "text", "last": True, "token": menu[digit]}
    return None  # setup, interrupt and anything else need no spoken reply


def valid_twilio_signature(auth_token, url, params, signature):
    """Twilio signs webhook posts with HMAC SHA1 of url plus sorted params."""
    if not auth_token or not signature:
        return False
    data = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(expected, signature)
