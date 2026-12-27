# Kadai Call

A phone assistant prototype for a small shop. Callers can order rice or milk, check stock and prices, or ask about pending udhaar using plain English, common Tanglish or Hinglish phrases.

## Why it was built

Small shop owners cannot always stop counter work to answer routine phone calls. Kadai Call was built as a Twilio hackathon prototype (notes in the original README plan registration on 30 Dec 2026, Twilio promo code close on 23 Jan 2027 at 1.30 am IST, and submission by 25 Jan 2027 IST before the 26 Jan 2027 hard close) so a single shop brain can power both a local browser simulator and real Twilio voice webhooks.

## What it does

* Understands simple English alongside common Tanglish and Hinglish expressions (for example `anna rendu kg arisi venum`, `paal irukka`, `bhaiya do packet doodh chahiye`, `mera udhaar bakaya kitna hai`).
* Handles orders with confirmation and cancellation, stock and price checks, and pending udhaar lookups.
* Serves a local browser simulator at `/`, session reset at `/simulate/reset`, and JSON endpoints at `/simulate` and `/relay` (ConversationRelay event simulator with DTMF & wire payload preview) so it can be tried with zero Twilio account or charges.
* Exposes Twilio Gather webhooks at `/voice` and `/voice/handle`, returning valid `en-IN` TwiML.
* Generates validated ConversationRelay TwiML at `/twiml` when `PUBLIC_BASE_URL` is a valid `http(s)`/`ws(s)` URL (falling back safely to Gather otherwise), includes RFC 6455 `ws_accept_key` helper and hardened `relay_reply` error handling in `app/twiml.py`.
* Verifies Twilio HMAC SHA1 webhook signatures when `TWILIO_AUTH_TOKEN` is set.

## Tech used

* Python standard library only (`wsgiref.simple_server`, `hmac`, `hashlib`, `xml.sax.saxutils`, `json`)
* Plain HTML simulator in `app/simulator.html`
* `unittest` for shop logic, TwiML, signature and HTTP route tests in `tests/test_shop.py`

## How to run it

Run a sample call in the terminal with no keys needed:

```bash
python3 -m app.cli --demo
```

Or start the local server and simulator page:

```bash
python3 -m app.server
```

Then open http://localhost:8000 and tap a sample phrase.

Environment variables listed in `.env.example` are optional for local use: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, `PUBLIC_BASE_URL` and `PORT`.

## How to test it

```bash
python3 -m unittest discover -s tests -v
```

## Current status and limits

* All 17 tests pass offline with zero external dependencies and zero Twilio charges.
* Uses sample inventory and a sample udhaar book in `app/shop.py`, with sessions held in memory.
* The Gather webhook route (`/voice`, `/voice/handle`) and ConversationRelay event simulator (`/relay`, plus TwiML + RFC 6455 `ws_accept_key` helper) work locally. A live public `wss://` WebSocket listener is not deployed yet (needs a public HTTPS host and Twilio promo code/number).
* No live Twilio number or promo code has been connected in this checkout yet.

## Licence

MIT. See `LICENSE`.
