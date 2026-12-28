# Kadai Call

A code-switched phone assistant prototype for a small Indian kirana shop. Callers can order rice or milk, check stock and prices, or ask about pending udhaar in plain English, Tanglish, or Hinglish — powered by one Python shop brain that drives both a zero-credential local simulator and Twilio Voice webhooks.

> **Twilio Voice AI Hackathon** · Final close: **26 Jan 2027**
> **Demo posture:** Zero real Twilio calls or SMS are placed in this repository. All local runs are explicitly labelled **`MOCK`**.

---

## Judge Quickstart (<30 seconds)

No API keys, no installs, Python 3 standard library only:

```bash
git clone https://github.com/Sudharsan-T/kadai-call.git
cd kadai-call
python3 -m app.server
```

1. Open **http://localhost:8000** (note the **`MOCK · no Twilio creds`** badge in the header).
2. Click **Run 30s Demo** (completes in ~3 seconds).
3. Verify the three proofs on screen at once:
   - **Call transcript & Order slip:** Tanglish order (`anna rendu kg arisi venum` → `aama confirm` → **Order #101**, `₹120`) + Hinglish udhaar lookup (`mera udhaar bakaya kitna hai` → `ravi` → `₹450`).
   - **Shop ledger (open by default):** live `rice` stock drops **40 → 38 kg**.
   - **Twilio proof panel:** webhook lifecycle strip (`POST /voice` → `/voice/handle` or `/twiml` → `POST /voice/status`), status event pills (`initiated → ringing → in-progress → completed`), and real inspectable **`Gather TwiML`** / **`Relay TwiML`** XML from `GET /twilio/trace` (with **`preview only`** badge when `PUBLIC_BASE_URL` is unset).

Optional terminal smoke (no browser needed):

```bash
python3 -m app.cli --demo
```

Run tests:

```bash
python3 -m unittest discover -s tests -v
```

---

## Mock vs Live Matrix

| Layer | Local demo (`MOCK`) | With Twilio creds (`LIVE` config) |
|---|---|---|
| Shop brain (`app/shop.py`) | Deterministic English/Tanglish/Hinglish rules (sample in-memory stock & udhaar) | Same rules engine (clean seam to swap in an LLM later) |
| Gather TwiML (`POST /voice`, `/voice/handle`) | Returns valid `en-IN` `<Gather input="speech">` XML | Same route, HMAC-SHA1 signature enforced |
| ConversationRelay TwiML (`POST /twiml`) | Safe Gather fallback when `PUBLIC_BASE_URL` unset; UI preview labelled **`preview only`** | Returns `<Connect><ConversationRelay url="wss://.../ws">` XML |
| Relay event loop (`POST /relay`) | JSON simulator for `setup`, `prompt`, `dtmf`, `interrupt`, `error` | Live `wss://` WebSocket listener **not yet deployed** (needs public HTTPS host) |
| Status callback (`POST /voice/status`) | Accepts mock form/JSON lifecycle events (`mock-local`) | Accepts signed Twilio form callbacks (`twilio-signed`) |
| Real PSTN calls / SMS | **None** (`live_calls_placed: false`) | **Blocked** — requires Twilio account creds & number (below) |

---

## Exact Twilio Credentials Blocker

Copy `.env.example` to `.env` (never commit `.env`) when moving from `MOCK` to live webhook testing:

```env
TWILIO_ACCOUNT_SID=   # required for Twilio REST/console wiring
TWILIO_AUTH_TOKEN=    # enables HMAC-SHA1 X-Twilio-Signature enforcement (switches mode MOCK -> LIVE)
TWILIO_PHONE_NUMBER=  # required to point an inbound number at /voice or /twiml
PUBLIC_BASE_URL=      # public https:// origin required for /twiml ConversationRelay & signed callbacks
PORT=                 # optional (default 8000)
```

Also note: a live `wss://` WebSocket server loop is **not** included in this stdlib-only WSGI prototype; `app/twiml.py` provides validated TwiML + RFC 6455 `ws_accept_key` + `relay_reply` handlers ready for deployment behind a WebSocket-capable host.

---

## Endpoints

| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Warm-paper local simulator (`Run 30s Demo`, DTMF keypad, open Shop ledger, Twilio proof panel) |
| `/health` | GET | Server health, `mode` (`MOCK`/`LIVE`), `demo_mode`, `live_calls_placed: false`, signature & Relay WS readiness |
| `/catalog` | GET | Live sample inventory & udhaar book snapshot |
| `/twilio/trace` | GET | Read-only TwiML XML (`gather_twiml`, `relay_twiml`), webhook flow, status events & `MOCK`/`LIVE` status (optional `?callSid=`) |
| `/simulate` | POST | Local Gather-style JSON chat turn (`{"session", "text"}`) |
| `/simulate/reset` | POST | Clear a session and its status timeline (`{"session"}`) |
| `/relay` | POST | ConversationRelay JSON event simulator (`setup`, `prompt`, `dtmf`, `interrupt`, `error`) |
| `/voice` | GET/POST | Twilio inbound webhook returning `en-IN` `<Gather>` TwiML |
| `/voice/handle` | GET/POST | Twilio `SpeechResult` webhook returning next `<Gather>` TwiML |
| `/voice/status` | GET/POST | Twilio call lifecycle callback (`queued`, `initiated`, `ringing`, `in-progress`, `completed`, `busy`, `failed`, `no-answer`, `canceled`) |
| `/twiml` | GET/POST | `<Connect><ConversationRelay>` TwiML when `PUBLIC_BASE_URL` is valid, else safe `<Gather>` fallback |

---

## Docs

- [`CAPTAIN.md`](CAPTAIN.md) — rubric weights, gap matrix, scope guard, final scores & tracker note
- [`SUBMISSION.md`](SUBMISSION.md) — Twilio Voice AI Hackathon submission draft
- [`DEMO.md`](DEMO.md) — timed <2 minute demo script & fallback CLI flow

## Tech & Hygiene

- Python standard library only (`wsgiref.simple_server`, `hmac`, `hashlib`, `xml.sax.saxutils`, `json`, `re`)
- Flat warm-paper static UI (`app/simulator.html`, `app/static/styles.css`, `app/static/app.js`) — cream/espresso/olive/amber/terracotta, zero gradients, zero purple/blue, zero inline handlers, zero `innerHTML`, `>=44px` touch targets
- Security: word-boundary intent/item matching, zero/negative qty guards, confirm-time stock re-check, 64 KB body cap, 500-session cap, 50-event status cap, path-traversal-safe static serving, HMAC-SHA1 verification for both POST form bodies and GET query strings when `TWILIO_AUTH_TOKEN` is set

## Licence

MIT. See [`LICENSE`](LICENSE).
