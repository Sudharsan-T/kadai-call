# Kadai Call

A phone assistant prototype for a small shop. Callers can order rice or milk, check stock and prices, or ask about pending udhaar using plain English, common Tanglish or Hinglish phrases.

## Why it was built

Small shop owners cannot always stop counter work to answer routine phone calls. Kadai Call is a Twilio AI Hackathon prototype (apply by 12 Jan 2027, final close 26 Jan 2027) so a single shop brain can power both a local browser simulator and real Twilio voice webhooks with zero credentials needed for judges.

## What it does

* Understands simple English alongside common Tanglish and Hinglish expressions (for example `anna rendu kg arisi venum`, `paal irukka`, `bhaiya do packet doodh chahiye`, `mera udhaar bakaya kitna hai`).
* Uses word-boundary intent matching, rejects zero/negative quantities, and re-checks live stock at confirmation time.
* Handles orders with confirmation and cancellation, stock and price checks, and pending udhaar lookups.
* Serves a warm-paper local browser simulator at `/` (with separated `/static/styles.css`, `/static/app.js`, and `/favicon.svg`), live stock/udhaar ledger at `/catalog`, session reset at `/simulate/reset`, and JSON endpoints at `/simulate` and `/relay` (ConversationRelay event simulator with DTMF & wire payload preview) so judges can try it with zero Twilio account or charges.
* Exposes Twilio Gather webhooks at `/voice` and `/voice/handle` (supporting both POST form bodies and GET query strings), returning valid `en-IN` TwiML.
* Generates validated ConversationRelay TwiML at `/twiml` when `PUBLIC_BASE_URL` is a valid `http(s)`/`ws(s)` URL (falling back safely to Gather otherwise), includes RFC 6455 `ws_accept_key` helper and hardened `relay_reply` error handling in `app/twiml.py`.
* Verifies Twilio HMAC SHA1 webhook signatures when `TWILIO_AUTH_TOKEN` is set, and runs cleanly in demo mode when it is unset (surfaced in `/health` as `"demo_mode": true`).

## Tech used

* Python standard library only (`wsgiref.simple_server`, `hmac`, `hashlib`, `xml.sax.saxutils`, `json`)
* Separated static HTML/CSS/JS simulator (`app/simulator.html`, `app/static/styles.css`, `app/static/app.js`) in a flat warm-paper editorial palette (cream, espresso ink, olive, amber, terracotta — zero gradients, no external fonts or frameworks)
* `unittest` for shop logic, TwiML, signature, static hygiene, and HTTP route tests in `tests/test_shop.py`

## How to run it

Run a sample call in the terminal with no keys needed:

```bash
python3 -m app.cli --demo
```

Or start the local server and simulator page:

```bash
python3 -m app.server
```

Then open http://localhost:8000 and tap a sample phrase, press a DTMF key, or open the **Shop ledger** to see live stock decrement after confirming an order.

Environment variables listed in `.env.example` are optional for local use: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, `PUBLIC_BASE_URL` and `PORT`.

## How to test it

```bash
python3 -m unittest discover -s tests -v
```

## Current status and limits

* All 20 tests pass offline with zero external dependencies and zero Twilio charges.
* Uses sample inventory and a sample udhaar book in `app/shop.py`, with sessions held in memory (capped at 500 sessions; request bodies capped at 64 KB).
* The Gather webhook route (`/voice`, `/voice/handle`) and ConversationRelay event simulator (`/relay`, plus TwiML + RFC 6455 `ws_accept_key` helper) work locally. A live public `wss://` WebSocket listener is not deployed yet (needs a public HTTPS host and Twilio promo code/number).
* No live Twilio calls or SMS are placed in demo mode.

## Licence

MIT. See `LICENSE`.
