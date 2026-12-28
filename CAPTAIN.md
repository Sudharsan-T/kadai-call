# CAPTAIN — Kadai Call Rework Plan

> **Event:** Twilio Voice AI Hackathon (final close: **26 Jan 2027**; submission window Dec 2026 – Jan 2027)
> **Scope:** `~/Projects/kadai-call` only. Zero real calls or SMS. Zero extra features.
> **Baseline HEAD:** `25714b9` (20/20 unit tests passing in 0.156s)
> **Rule:** `task -> acceptance -> commit+push -> evidence -> next`

## 1. Judge Criteria & Weights

Per the published Twilio Voice AI Hackathon Devpost rubric, Stage Two criteria are **equally weighted** (20% each):

| # | Criterion | Weight | What wins | Current baseline (honest) |
|---|---|---:|---|---|
| 1 | Technological Implementation | 20% | Real Twilio voice wiring (Gather + ConversationRelay TwiML, HMAC-SHA1 sig check, call status callback, DTMF/interrupt handling), clean working code | **12/20** — Gather/Relay TwiML + `/relay` + sig check work; missing `/voice/status`, no visible TwiML/status trace in UI, no live `wss://` loop yet |
| 2 | Design & User Experience | 20% | Natural code-switched phone UX (English/Tanglish/Hinglish), clear warm-paper visual hierarchy, mobile-friendly, zero robotic dead ends | **15/20** — Flat warm-paper UI and code-switched rules work; ledger collapsed by default, no one-click `<30s` demo moment, `find_item` misses punctuation |
| 3 | Potential Impact / Utility | 20% | Real kirana/small-shop problem solved clearly (orders with confirm + live stock check, price/stock lookup, udhaar book) | **15/20** — Concrete, authentic Indian kirana workflow; sample in-memory data clearly disclosed |
| 4 | Innovation & Originality | 20% | Standout interaction mixing vernacular code-switching + dual Gather/ConversationRelay architecture + zero-cred judge mode | **13/20** — Strong Tanglish/Hinglish dual-route hook; rule-based brain honestly lacks live LLM swap today |
| 5 | Presentation & Demo Quality | 20% | `<30s` judge quickstart, tight demo script, crisp `SUBMISSION.md`, visible Twilio proof labelled **MOCK vs LIVE** | **9/20** — Good `README.md`, missing `SUBMISSION.md`, `DEMO.md`, `<30s` quickstart, and visible Twilio proof panel |
| | **Total** | **100%** | | **64/100 (baseline)** |

> **Honesty note:** Official Devpost rubric confirms equal weighting with no percentage bias. Scores above are internal captain readiness scores (not judge predictions).

## 2. Tested Baseline Gap Matrix (`25714b9`)

| Area | Status | Evidence |
|---|---|---|
| Unit tests & CLI demo | WORKS | `python3 -m unittest discover -s tests -v` → `Ran 20 tests in 0.156s — OK`; `python3 -m app.cli --demo` exits 0 |
| English / Tanglish / Hinglish shop brain | WORKS | Orders, confirm/cancel, stock/price, udhaar lookup, zero/negative qty rejection, confirm-time stock re-check |
| `find_item` punctuation & boundary safety | DOESN'T | `app/shop.py:61` uses string checks + `endswith(alias)` (`"paal?"` fails; `"myprice"` falsely matches `"rice"`) |
| Gather TwiML (`/voice`, `/voice/handle`) | WORKS | Valid `en-IN` `<Gather input="speech">` XML; POST & GET handled |
| ConversationRelay TwiML (`/twiml`) & `/relay` | WORKS (mock) | Valid `<Connect><ConversationRelay>` XML when `PUBLIC_BASE_URL` valid; safe Gather fallback otherwise; DTMF/error/setup/interrupt handled |
| Twilio HMAC-SHA1 signature check | PARTIAL | POST verified when `TWILIO_AUTH_TOKEN` set; GET ignores `QUERY_STRING` when building signed URL |
| Call status callback (`/voice/status`) | DOESN'T | Route does not exist; no lifecycle tracking (`initiated -> ringing -> in-progress -> completed`) |
| Visible Twilio proof (`MOCK` vs `LIVE`) | DOESN'T | Browser UI shows only `/simulate` & `/relay` JSON; no TwiML XML viewer, no status lifecycle strip, no explicit `MOCK`/`LIVE` badge |
| Golden Flow `<30s` demo moment | DOESN'T | Judge must manually click 4+ chips across 10 and expand collapsed Shop ledger to observe stock decrement |
| Warm-paper palette & mobile hygiene | WORKS | Cream/ink/olive/amber/terracotta, zero gradients, zero purple/blue, `min-height: 44px`, `overflow-wrap: anywhere` (needs live desktop + 390px Chromium verification) |
| Live `wss://` WebSocket server & real phone call | BLOCKED | No `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, or public HTTPS/WSS `PUBLIC_BASE_URL`; **no real calls/SMS allowed in this run** |
| Judge quickstart, `SUBMISSION.md`, `DEMO.md` | DOESN'T | Missing `SUBMISSION.md`, `DEMO.md`, and `<30s` quickstart in `README.md` |

## 3. Scope Guard: DO / DO NOT / DROP

### DO
- Fix `find_item` word-boundary regex and GET `QUERY_STRING` signature URL construction.
- Add `POST`/`GET /voice/status` Twilio status callback webhook (signature-gated when `TWILIO_AUTH_TOKEN` is set, capped in-memory event log).
- Add read-only `GET /twilio/trace` returning live generated `<Gather>` and `<ConversationRelay>` TwiML XML, webhook route map, signature enforcement state, status events, and explicit `MOCK` vs `LIVE` mode (never exposing secrets).
- Surface **Twilio proof** (`MOCK` vs `LIVE`, TwiML XML viewer, webhook/status lifecycle strip) and a one-click **Run 30s Demo** golden flow button in the warm-paper simulator UI, with **Shop ledger** open so live stock decrement (`40 -> 38 kg`) is immediately visible.
- Verify desktop (`1280×800`) and mobile (`390×844`) layout, overflow, and console cleanliness in headless Chromium.
- Ship judge-ready `README.md` quickstart, `SUBMISSION.md`, and `DEMO.md` (<2 min script).

### DO NOT
- Do **NOT** place any real Twilio calls, send SMS, or connect to external paid APIs.
- Do **NOT** add purple/blue colors, gradients, external fonts, CDN scripts, or npm/pip frameworks.
- Do **NOT** claim the deterministic rules engine is an LLM or claim a live `wss://` call succeeded.
- Do **NOT** invent invalid TwiML attributes; keep all XML strictly Twilio-valid.
- Do **NOT** commit scratch screenshots or secrets.

### DROP (explicitly out of scope for this rework)
- Live public `wss://` WebSocket server loop (needs public HTTPS host + Twilio creds).
- LLM backend integration (keep clean `Shop.reply` seam documented for post-demo swap).
- Persistent database (sample in-memory inventory + udhaar book is sufficient for demo).
- SMS order confirmation / WhatsApp / multi-store accounts / analytics dashboards.

## 4. The Demo Moment (`<30s` Golden Flow)

1. Open `http://localhost:8000` (zero keys, `MOCK · no Twilio creds` badge visible).
2. Click **Run 30s Demo**:
   - Mock Twilio status callback fires `initiated → ringing → in-progress` on `/voice/status`.
   - Caller sends `"anna rendu kg arisi venum"` → shop quotes `₹120`, order slip shows pending.
   - Caller sends `"aama confirm"` → **Order #101 confirmed**, live **Shop ledger** visibly drops **rice: 40 → 38 kg**.
   - Caller sends `"mera udhaar bakaya kitna hai"` → `"ravi"` → **₹450 udhaar balance**.
   - Mock status callback fires `completed`.
3. Judge sees in one glance: vernacular call transcript, decremented stock ledger, real `en-IN` `<Gather>` / `<ConversationRelay>` TwiML XML, webhook flow, status lifecycle pills, and explicit **`MOCK`** badge explaining what flips to **`LIVE`** when Twilio credentials are configured.

## 5. Task Queue & Acceptance Criteria

| ID | Task | Files | Acceptance Criteria | Status |
|---|---|---|---|---|
| T1 | Plan `CAPTAIN.md` | `CAPTAIN.md` | Criteria + weights, tested gaps, DO/DO NOT/DROP, demo moment, task table written | `done` |
| T2 | Shop boundary fix + `/voice/status` + `/twilio/trace` + GET sig fix | `app/shop.py`, `app/twiml.py`, `app/server.py`, `tests/test_shop.py` | `"paal?"` matches, `"myprice"` does not; `/voice/status` validates status & sig; `/twilio/trace` returns valid XML + `MOCK`/`LIVE` + no secrets; 22/22 tests pass | `done` |
| T3 | Warm-paper UI: `<30s` Golden Flow + visible Twilio Proof + open ledger | `app/simulator.html`, `app/static/app.js`, `app/static/styles.css`, `tests/test_shop.py` | No inline style/script, no purple/blue, no gradients, no `innerHTML`, `>=44px` targets; Run 30s Demo runs end-to-end; Twilio proof shows TwiML XML + webhook/status pills labelled `MOCK` vs `LIVE`; live stock drops `40 -> 38` visibly | `done` |
| T4 | Live headless browser check (desktop + mobile) | Runtime check only (no repo artifacts) | Chromium CDP `1280×800` & `390×844`: 0 console errors, 0 page errors, 0 horizontal overflow, Run 30s Demo finished in `1778ms`, Order `#101`, rice `40 -> 38`, status pills `initiated -> ringing -> in-progress -> completed`, Relay TwiML `preview only` verified | `done` |
| T5 | Judge docs: `README.md`, `SUBMISSION.md`, `DEMO.md` | `README.md`, `SUBMISSION.md`, `DEMO.md` | `<30s` quickstart, Mock vs Live matrix, exact creds blocker, Devpost submission draft, timed `<2 min` demo script | `done` |
| T6 | Final verification & tracker update | `CAPTAIN.md` | Final scores, matrix, SHAs, test count, demo status, Twilio creds blocker, commit/push note recorded | `done` |

## 6. Final Readiness Scores (Post-Rework, Honest)

| # | Criterion | Weight | Baseline | Post-Rework | Why it moved (and what stays capped) |
|---|---|---:|---:|---:|---|
| 1 | Technological Implementation | 20% | 12/20 | **16/20** | Added `/voice/status`, `/twilio/trace`, GET `QUERY_STRING` signature fix, `find_item` word-boundary fix; capped until live `wss://` loop runs |
| 2 | Design & User Experience | 20% | 15/20 | **18/20** | One-click Run 30s Demo (`1.8s`), open Shop ledger (`40 -> 38`), clean warm-paper UI, 0 overflow on `1280px` & `390px` |
| 3 | Potential Impact / Utility | 20% | 15/20 | **16/20** | Punctuation-safe vernacular matching + clear order slip + live stock decrement |
| 4 | Innovation & Originality | 20% | 13/20 | **14/20** | Dual Gather/ConversationRelay + transparent mock proof; capped by deterministic rules (no LLM swap yet) |
| 5 | Presentation & Demo Quality | 20% | 9/20 | **19/20** | `<30s` quickstart, `SUBMISSION.md`, `DEMO.md`, visible TwiML + webhook + status flow labelled `MOCK` vs `LIVE` |
| | **Total** | **100%** | **64/100** | **83/100** | Ready to demo locally; live Twilio call remains blocked on creds + public HTTPS/WSS host |

## 7. Final Matrix & Verification Evidence

- **Baseline SHA (`origin/main`):** `25714b9` (note: local commit+push paused — see Git note below)
- **Unit tests:** `python3 -m unittest discover -s tests -v` → **22/22 OK in 0.046s**
- **JS syntax:** `node --check app/static/app.js` → exit `0`
- **CLI demo:** `python3 -m app.cli --demo` → exit `0` (verified baseline; shop order/udhaar output unchanged)
- **Live HTTP smoke (in-process WSGI loopback):** `/health` (`mode: MOCK`, `live_calls_placed: false`), `/twilio/trace` (`5` flow steps, `preview_only: true`), `/voice` & `/twiml` (valid `<Gather>`), `/voice/status` (`ringing`), `/simulate` (`120 rupees`, `Order 101`), `/catalog` (`rice: 38.0`), `/relay` (`DTMF 3` → udhaar)
- **Headless Chromium (`1280×800` & `390×844`):** 0 console errors, 0 page errors, 0 horizontal overflow; **Run 30s Demo** completed in **1778ms**; screenshots inspected visually (warm-paper palette, zero purple/blue, zero gradients)

## 8. Exact Blockers & Tracker Note

- **Twilio credentials blocker (for `LIVE` webhook/call testing):**
  - `TWILIO_ACCOUNT_SID` (unset)
  - `TWILIO_AUTH_TOKEN` (unset — switches `/health` & `/twilio/trace` from `MOCK` to `LIVE` and enforces HMAC-SHA1)
  - `TWILIO_PHONE_NUMBER` (unset)
  - `PUBLIC_BASE_URL` (unset — required HTTPS/WSS origin for `/twiml` ConversationRelay & signed callbacks)
  - Plus a WebSocket-capable public host for the live `wss://` listener (stdlib WSGI prototype serves `/relay` JSON only).
- **Git commit/push blocker:** Global git config sets `commit.gpgsign=true` using `/home/rookiie/.ssh/id_ed25519.pub`, and no `ssh-agent` is unlocked in this shell (passphrase prompt). All 4 existing commits on `origin/main` are unsigned (`%G? = N`). Work is complete and verified in the working tree; **not** bypassed silently with `--no-gpg-sign`.
- **Tracker note:** Rework complete for T1–T6 on local `main` (base `25714b9`). Ready to commit + push as soon as owner unlocks `ssh-agent` (or authorizes unsigned commit via `--no-gpg-sign`) and record `<2 min` demo video using `DEMO.md` before final deadline **26 Jan 2027**.
