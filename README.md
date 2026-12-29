# Kadai Call

**Demo:** No live website is deployed yet. Run it locally at `http://localhost:8000` in mock mode with no Twilio keys and no real phone calls placed. See [DEMO.md](DEMO.md) for the short walkthrough.

## What it does

Kadai Call helps a small Indian kirana shop answer routine phone calls in English, Tanglish, or Hinglish. Callers can place orders, ask for stock and prices, or check pending udhaar balances. One simple Python rule engine handles every turn, checks stock again before confirming an order, and returns Twilio Gather or ConversationRelay XML along with a local browser simulator and status trace.

This is a mock prototype. It does not place real phone calls or send SMS, and the shop brain uses plain rules instead of a language model.

## What we use

* Python 3 standard library only (`wsgiref`, `hmac`, `hashlib`, `json`, `re`, `xml.sax.saxutils`)
* Plain HTML, CSS, and JavaScript served from `app/static/` with no build step or external packages
* Twilio Gather TwiML, ConversationRelay TwiML preview, and `X-Twilio-Signature` verification
* Sample in memory inventory and udhaar records

## How to run

```bash
git clone https://github.com/Sudharsan-T/kadai-call.git
cd kadai-call
python3 -m app.server
```

Open `http://localhost:8000` and click **Run 30s Demo** to replay a sample Tanglish order, watch rice stock drop from 40 to 38 kg, check Ravi udhaar balance, and inspect the generated TwiML preview.

Terminal demo:

```bash
python3 -m app.cli --demo
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## Live Twilio notes

Real calls stay turned off until you set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, and a public HTTPS `PUBLIC_BASE_URL` (see `.env.example` and `render.yaml`). A live `wss://` WebSocket listener is not deployed yet; `app/twiml.py` holds the TwiML builders and event handlers ready for one.

## More docs

* [DEMO.md](DEMO.md)
* [SUBMISSION.md](SUBMISSION.md)
* [CAPTAIN.md](CAPTAIN.md)

MIT License. See [LICENSE](LICENSE).
