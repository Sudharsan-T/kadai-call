# Kadai Call — Demo Script (<2 minutes)

**Goal:** Show the entire Twilio voice + vernacular kirana shop proof clearly in under 2 minutes, with zero live calls/SMS and honest **`MOCK`** labelling.

## Setup (before recording)

```bash
cd ~/Projects/kadai-call
python3 -m app.server
```

Open **http://localhost:8000** in a browser (1280×800 or phone-width 390×844).
Confirm the header shows **`MOCK · no Twilio creds`**, the **Shop ledger** is open (`rice: 40`), and **Twilio proof** shows `Gather TwiML`.

---

## Beat-by-Beat Script (1:45 total)

### 0:00 – 0:15 · Hook
- **On screen:** Landing view (`Kadai Call`, `MOCK · no Twilio creds`, open Shop ledger with rice at `40`, Twilio proof card).
- **Say:** *"Small kirana owners miss orders when they can't drop the counter to answer routine calls. Kadai Call lets callers speak naturally in English, Tanglish, or Hinglish — powered by one Python brain that serves Twilio webhooks and a zero-credential local simulator. Zero real calls or SMS are placed here."*

### 0:15 – 0:45 · The `<30s` Golden Flow (Demo Moment)
- **Action:** Click **Run 30s Demo**.
- **On screen:**
  1. Status pills light up: `initiated (MOCK)` → `ringing (MOCK)` → `in-progress (MOCK)`.
  2. Caller says `"anna rendu kg arisi venum"` → Shop quotes `120 rupees`.
  3. Caller says `"aama confirm"` → **Order #101** appears in the Order slip.
  4. **Shop ledger** visibly decrements **rice: 40 → 38**.
  5. Caller switches to Hinglish: `"mera udhaar bakaya kitna hai"` → `"ravi"` → `450 rupees`.
  6. Final status pill: **`completed (MOCK)`**.
- **Say:** *"One click replays a full code-switched call. Rice drops live from 40 to 38 kg after confirmation, and the same call handles a Hinglish udhaar lookup without a robotic menu."*

### 0:45 – 1:15 · Twilio Proof (`MOCK` vs `LIVE`)
- **Action:** Scroll slightly to the **Twilio proof** panel.
- **Action:** Show **`Gather TwiML`** XML (`<Gather input="speech" language="en-IN" hints="...">`).
- **Action:** Click **`Relay TwiML`** tab — point out `<Connect><ConversationRelay url="wss://your-host.example/ws">` and the amber **`preview only`** badge.
- **Say:** *"Judges can inspect the exact Twilio XML our server generates — `en-IN` Gather with Tanglish/Hinglish speech hints, plus the ConversationRelay TwiML contract. Everything is honestly marked `MOCK` because no Twilio token or public `wss://` host is attached yet; setting `TWILIO_AUTH_TOKEN` enforces HMAC-SHA1 signature checks on every POST and GET webhook."*

### 1:15 – 1:35 · DTMF & Wire Inspection
- **Action:** Click **`DTMF 3: Udhaar`** in the keypad (switches smoothly to `Relay (/relay)`), then inspect **Latest JSON payload**.
- **Say:** *"Under ConversationRelay, keypad presses and stream errors are handled cleanly through the same shop brain, with live JSON inspection on screen."*

### 1:35 – 1:45 · Close & Honest Next Step
- **Say:** *"Zero dependencies, 22 offline unit tests passing, zero purple-slop UI. To flip from `MOCK` to live calls, all that's missing are Twilio credentials and a public HTTPS/WSS host for the WebSocket listener. Thanks!"*

---

## Fallback CLI Demo (no browser needed)

```bash
python3 -m app.cli --demo
python3 -m unittest discover -s tests -v
```
