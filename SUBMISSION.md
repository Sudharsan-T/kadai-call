# Kadai Call — Hackathon Submission Draft

> **Event:** Twilio Voice AI Hackathon (final close: **26 Jan 2027**)
> **Repository:** `https://github.com/Sudharsan-T/kadai-call`
> **Honest posture:** Local zero-credential **`MOCK`** demo works end-to-end with zero real Twilio calls or SMS placed. Live PSTN calls and a public `wss://` ConversationRelay listener remain blocked on Twilio credentials and public HTTPS hosting.

## Tagline

Code-switched phone counter assistant for small Indian kirana shops — English, Tanglish, and Hinglish orders, stock checks, and udhaar lookups wired directly to Twilio Gather and ConversationRelay TwiML.

## Problem

Small kirana shop owners cannot stop serving walk-in customers every time the phone rings for routine asks: *"anna rendu kg arisi venum"*, *"paal irukka"*, *"mera udhaar bakaya kitna hai"*. Existing IVR menus feel robotic and fail on everyday code-switching across Tamil-English and Hindi-English.

## Solution

**Kadai Call** shares a single shop brain (`app/shop.py`) across:
1. **Twilio Gather webhooks** (`POST /voice`, `POST /voice/handle`) returning valid `en-IN` TwiML XML with speech hints for English, Tanglish, and Hinglish aliases.
2. **Twilio ConversationRelay contract** (`POST /twiml` + `POST /relay` JSON event handler for `setup`, `prompt`, `dtmf`, `interrupt`, `error` + RFC 6455 `ws_accept_key` helper).
3. **Twilio Call Status callback** (`POST /voice/status`) tracking call lifecycle events (`initiated → ringing → in-progress → completed`) with HMAC-SHA1 signature verification when `TWILIO_AUTH_TOKEN` is configured.
4. **Zero-credential Judge Simulator** (`GET /`) with a one-click **Run 30s Demo** golden flow, open **Shop ledger** showing live stock decrement (`40 → 38 kg`), and a visible **Twilio proof** panel showing real TwiML XML, webhook flow, status events, and explicit **`MOCK` vs `LIVE`** labelling.

## Architecture

```mermaid
flowchart LR
  Caller["Caller (Browser / Twilio)"] --> Entry["/simulate · /voice · /twiml · /relay"]
  Entry --> Sig["HMAC-SHA1 Check (enforced when TWILIO_AUTH_TOKEN set)"]
  Sig --> Brain["Shop Brain (app/shop.py)"]
  Brain --> Ledger["In-Memory Stock & Udhaar Book"]
  Brain --> TwiML["TwiML Builder (app/twiml.py)"]
  TwiML --> Out["en-IN Gather / ConversationRelay XML"]
  Caller --> Status["POST /voice/status"]
  Status --> Trace["GET /twilio/trace (MOCK vs LIVE proof)"]
  TwiML --> Trace
```

## How It Meets Hackathon Criteria

- **Technological Implementation:** Valid `en-IN` `<Gather>` and `<Connect><ConversationRelay>` TwiML, POST & GET HMAC-SHA1 webhook signature verification, `/voice/status` lifecycle callback, DTMF + interrupt + error event handling, zero external dependencies.
- **Design & UX:** Flat warm-paper editorial UI (cream, espresso ink, olive, amber, terracotta; zero gradients, zero purple/blue), responsive down to `390×844` mobile, `>=44px` touch targets, code-switched natural responses.
- **Potential Impact / Utility:** Solves an authentic high-frequency kirana workflow — ordering with confirmation & confirm-time stock re-check, stock/price checks, and udhaar lookups.
- **Innovation & Originality:** Dual Gather/ConversationRelay architecture tailored to code-switched Indian vernacular speech with an honest zero-cost judge inspection surface.
- **Presentation & Demo Quality:** `<30s` judge quickstart, one-click **Run 30s Demo**, timed `<2 min` demo script (`DEMO.md`), and transparent **`MOCK` vs `LIVE`** proof panel.

## Mock vs Live Disclosure (No Slop)

- **Works locally right now (`MOCK`):** Shop brain (deterministic rules, sample in-memory inventory & udhaar), `/voice`, `/voice/handle`, `/twiml` (safe Gather fallback when `PUBLIC_BASE_URL` unset), `/relay` JSON events, `/voice/status` mock lifecycle events, `/twilio/trace` proof endpoint, warm-paper UI, CLI demo, 22 unit tests.
- **Blocked / Not yet live:** Real Twilio PSTN calls & SMS, public `wss://` ConversationRelay WebSocket server loop, and LLM backend swap inside `Shop.reply`.
- **Exact blockers to go live:** `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, and a public HTTPS/WSS `PUBLIC_BASE_URL` hosting a WebSocket listener for `/ws`.

## Verification Summary

- Unit tests: `python3 -m unittest discover -s tests -v` (22 tests passing offline)
- CLI demo: `python3 -m app.cli --demo` (exit 0)
- Live browser check: desktop `1280×800` & mobile `390×844` headless Chromium verification recorded in `CAPTAIN.md`
