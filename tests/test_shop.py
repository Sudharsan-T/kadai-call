import base64
import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from app.server import MAX_ID_LEN, STATUS_EVENTS, application, reset_rate_limits
from app.shop import Session, Shop, find_item
from app.twiml import (conversation_relay_twiml, gather_twiml, relay_reply,
                       relay_ws_url, valid_twilio_signature, ws_accept_key)

ROOT = Path(__file__).resolve().parents[1]


class ShopTest(unittest.TestCase):
    def setUp(self):
        self.shop, self.s = Shop(), Session()

    def test_tanglish_order_and_confirm(self):
        r = self.shop.reply(self.s, "anna rendu kg arisi venum")
        self.assertIn("120 rupees", r)
        r = self.shop.reply(self.s, "aama confirm")
        self.assertIn("Order 101", r)
        self.assertEqual(self.shop.items["rice"][2], 38)
        self.assertEqual(len(self.s.orders), 1)

    def test_hinglish_order_and_cancel(self):
        r = self.shop.reply(self.s, "bhaiya do packet doodh chahiye")
        self.assertIn("60 rupees", r)
        r = self.shop.reply(self.s, "nahi cancel")
        self.assertIn("cancel", r.lower())
        self.assertEqual(self.shop.items["milk"][2], 25)

    def test_stock_and_price(self):
        self.assertIn("stock", self.shop.reply(self.s, "paal irukka"))
        self.assertIn("45 rupees", self.shop.reply(self.s, "sugar price evlo"))

    def test_udhaar_with_and_without_name(self):
        self.assertIn("800 rupees", self.shop.reply(self.s, "en kadan evlo, murugan"))
        self.shop.reply(self.s, "mera udhaar bakaya kitna hai")
        self.assertIn("120 rupees", self.shop.reply(self.s, "priya"))

    def test_over_stock_and_unknown(self):
        self.assertIn("40 kg rice", self.shop.reply(self.s, "50 kg rice venum"))
        self.assertIn("Sorry", self.shop.reply(self.s, "what is the weather"))

    def test_word_boundaries_zero_qty_and_concurrent_stock_check(self):
        # "this" must not match "hi" greeting.
        self.assertIn("Sorry", self.shop.reply(self.s, "this is unrelated"))
        # Zero and negative quantities rejected.
        self.assertIn("zero", self.shop.reply(self.s, "0 kg rice venum").lower())
        self.assertIn("zero", self.shop.reply(self.s, "-2 kg rice venum").lower())
        # Word-boundary confirm/cancel safety on pending order.
        self.shop.reply(self.s, "1 kg rice venum")
        self.assertTrue(self.s.pending)
        self.shop.reply(self.s, "I know the book")  # "know"!=no, "book"!=ok
        self.assertTrue(self.s.pending)
        # Cancel wins when both confirm and cancel appear.
        r = self.shop.reply(self.s, "ok cancel")
        self.assertIn("cancel", r.lower())
        self.assertFalse(self.s.pending)
        # Stock re-checked at confirm time across two callers.
        s2 = Session()
        self.shop.reply(self.s, "30 kg rice venum")
        self.shop.reply(s2, "30 kg rice venum")
        self.assertIn("Order 101", self.shop.reply(self.s, "yes confirm"))
        r2 = self.shop.reply(s2, "yes confirm")
        self.assertIn("10 kg rice", r2)
        self.assertEqual(self.shop.items["rice"][2], 10)

    def test_find_item_punctuation_and_word_boundaries(self):
        self.assertEqual(find_item("paal?"), "milk")
        self.assertEqual(find_item("anna rendu kg arisi."), "rice")
        self.assertEqual(find_item("milk!"), "milk")
        self.assertEqual(find_item("tea powder evlo?"), "tea")
        self.assertIsNone(find_item("myprice is high"))
        self.assertIsNone(find_item("toil and trouble"))


class TwimlTest(unittest.TestCase):
    def test_gather_is_valid_xml_with_speech(self):
        root = ET.fromstring(gather_twiml("Rice & milk <ready>?"))
        gather = root.find("Gather")
        self.assertEqual(gather.get("input"), "speech")
        self.assertEqual(gather.get("action"), "/voice/handle")
        self.assertIn("Rice & milk", gather.find("Say").text)

    def test_conversation_relay_twiml(self):
        root = ET.fromstring(conversation_relay_twiml("wss://example.com/ws"))
        relay = root.find("Connect/ConversationRelay")
        self.assertEqual(relay.get("url"), "wss://example.com/ws")
        self.assertTrue(relay.get("welcomeGreeting"))

    def test_relay_messages(self):
        shop, s = Shop(), Session()
        self.assertIsNone(relay_reply(shop, s, {"type": "setup", "callSid": "CA1"}))
        out = relay_reply(shop, s, {"type": "prompt", "voicePrompt": "paal irukka"})
        self.assertEqual(out["type"], "text")
        self.assertTrue(out["last"])
        self.assertIsNone(relay_reply(shop, s, {"type": "interrupt"}))
        dtmf = relay_reply(shop, s, {"type": "dtmf", "digit": "3"})
        self.assertIn("udhaar", dtmf["token"].lower())
        self.assertTrue(s.awaiting_name)

        empty_prompt = relay_reply(shop, s, {"type": "prompt", "voicePrompt": "   "})
        self.assertIn("could not hear", empty_prompt["token"].lower())
        bad_dtmf = relay_reply(shop, s, {"type": "dtmf", "digit": "9"})
        self.assertIn("Press 1", bad_dtmf["token"])
        err_msg = relay_reply(shop, s, {"type": "error", "description": "boom"})
        self.assertIn("error", err_msg["token"].lower())
        with self.assertRaises(ValueError):
            relay_reply(shop, s, "not-a-dict")
        with self.assertRaises(ValueError):
            relay_reply(shop, s, {})

    def test_relay_url_validation_and_ws_accept_key(self):
        self.assertEqual(relay_ws_url("https://shop.example.com/"), "wss://shop.example.com/ws")
        self.assertEqual(relay_ws_url("http://localhost:8000"), "ws://localhost:8000/ws")
        self.assertIsNone(relay_ws_url(""))
        self.assertIsNone(relay_ws_url("ftp://example.com"))
        with self.assertRaises(ValueError):
            conversation_relay_twiml("https://not-a-ws.example.com")
        # RFC 6455 section 1.3 canonical test vector
        self.assertEqual(
            ws_accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )
        with self.assertRaises(ValueError):
            ws_accept_key("")

    def test_signature(self):
        url, params = "https://example.com/voice", {"CallSid": "CA1", "From": "+91"}
        data = url + "CallSidCA1From+91"
        sig = base64.b64encode(
            hmac.new(b"token", data.encode(), hashlib.sha1).digest()).decode()
        self.assertTrue(valid_twilio_signature("token", url, params, sig))
        self.assertFalse(valid_twilio_signature("token", url, params, "bad"))
        self.assertFalse(valid_twilio_signature("", url, params, sig))


def call_wsgi(path, body=b"", method="POST", extra_headers=None):
    captured = {}
    environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
               "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    if extra_headers:
        environ.update(extra_headers)
    out = b"".join(application(environ, lambda s, h: captured.update(status=s, headers=dict(h))))
    return captured["status"], out.decode()


def call_wsgi_full(path, body=b"", method="POST", extra_headers=None):
    captured = {}
    environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
               "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    if extra_headers:
        environ.update(extra_headers)
    out = b"".join(application(environ, lambda s, h: captured.update(status=s, headers=dict(h))))
    return captured["status"], captured["headers"], out.decode()


class ServerTest(unittest.TestCase):
    def test_simulate_round_trip(self):
        status, body = call_wsgi("/simulate", json.dumps(
            {"session": "t1", "text": "anna rendu kg arisi venum"}).encode())
        self.assertEqual(status, "200 OK")
        self.assertIn("120 rupees", json.loads(body)["reply"])

    def test_judge_demo_flow_and_health(self):
        status, health = call_wsgi("/health", method="GET")
        self.assertEqual(status, "200 OK")
        self.assertTrue(json.loads(health)["ok"])

        steps = [
            ("anna rendu kg arisi venum", "120 rupees"),
            ("aama confirm", "Order"),
            ("bhaiya do packet doodh chahiye", "60 rupees"),
            ("haan confirm", "Order"),
            ("mera udhaar bakaya kitna hai", "naam"),
            ("ravi", "rupees"),
            ("nandri", "nandri anna"),
        ]
        for text, expected in steps:
            with self.subTest(text=text):
                st, body = call_wsgi("/simulate", json.dumps({"session": "judge-demo", "text": text}).encode())
                self.assertEqual(st, "200 OK")
                self.assertIn(expected.lower(), json.loads(body)["reply"].lower())

    def test_bad_json_and_empty_inputs(self):
        status, _ = call_wsgi("/simulate", b"{bad")
        self.assertTrue(status.startswith("400"))
        status, _ = call_wsgi("/simulate", b'["not-an-object"]')
        self.assertTrue(status.startswith("400"))
        status, body = call_wsgi("/simulate", json.dumps({"session": "empty", "text": ""}).encode())
        self.assertEqual(status, "200 OK")
        self.assertIn("reply", json.loads(body))
        status, body = call_wsgi("/voice/handle", b"CallSid=CA10&SpeechResult=")
        self.assertEqual(status, "200 OK")
        self.assertIn("could not hear", body.lower())

    def test_voice_webhooks_and_signature_enforcement(self):
        with patch.dict(os.environ, {}, clear=True):
            status, body = call_wsgi("/voice")
            self.assertIn("<Gather", body)
            status, body = call_wsgi(
                "/voice/handle", b"CallSid=CA9&SpeechResult=paal+irukka")
            self.assertIn("stock", body)
            status, body = call_wsgi("/twiml")
            self.assertIn("<Gather", body)  # no public base set, safe fallback

        with patch.dict(os.environ, {"PUBLIC_BASE_URL": "https://shop.example.com"}, clear=True):
            status, body = call_wsgi("/twiml")
            self.assertIn("ConversationRelay", body)
            self.assertIn("wss://shop.example.com/ws", body)

        token = "stub-auth-token"
        url = "https://shop.example.com/voice"
        params = {"CallSid": "CA7"}
        sig = base64.b64encode(
            hmac.new(token.encode(), (url + "CallSidCA7").encode(), hashlib.sha1).digest()
        ).decode()
        with patch.dict(os.environ, {"TWILIO_AUTH_TOKEN": token, "PUBLIC_BASE_URL": "https://shop.example.com"}, clear=True):
            status, _ = call_wsgi("/voice", b"CallSid=CA7")
            self.assertTrue(status.startswith("403"))
            status, body = call_wsgi("/voice", b"CallSid=CA7", extra_headers={"HTTP_X_TWILIO_SIGNATURE": sig})
            self.assertEqual(status, "200 OK")
            self.assertIn("<Gather", body)

            # GET Twilio signature includes query string in signed URL with empty params dict.
            get_url = "https://shop.example.com/voice?CallSid=CA7"
            get_sig = base64.b64encode(
                hmac.new(token.encode(), get_url.encode(), hashlib.sha1).digest()
            ).decode()
            st_bad_get, _ = call_wsgi("/voice", method="GET", extra_headers={"QUERY_STRING": "CallSid=CA7"})
            self.assertTrue(st_bad_get.startswith("403"))
            st_ok_get, body_ok_get = call_wsgi(
                "/voice",
                method="GET",
                extra_headers={"QUERY_STRING": "CallSid=CA7", "HTTP_X_TWILIO_SIGNATURE": get_sig},
            )
            self.assertEqual(st_ok_get, "200 OK")
            self.assertIn("<Gather", body_ok_get)

    def test_voice_status_callback_and_twilio_trace(self):
        STATUS_EVENTS.clear()
        with patch.dict(os.environ, {}, clear=True):
            st_bad, _ = call_wsgi("/voice/status", b"CallSid=CA-ST-1&CallStatus=made-up")
            self.assertTrue(st_bad.startswith("400"))

            for s_val in ("initiated", "ringing", "in-progress"):
                st, raw = call_wsgi("/voice/status", f"CallSid=CA-ST-1&CallStatus={s_val}".encode())
                self.assertEqual(st, "200 OK")
                data = json.loads(raw)
                self.assertTrue(data["ok"])
                self.assertEqual(data["mode"], "MOCK")
                self.assertEqual(data["source"], "mock-local")

            # JSON body accepted in mock mode for local simulator.
            st_j, raw_j = call_wsgi(
                "/voice/status",
                json.dumps({"CallSid": "CA-ST-1", "CallStatus": "completed", "CallDuration": "18"}).encode(),
                extra_headers={"CONTENT_TYPE": "application/json"},
            )
            self.assertEqual(st_j, "200 OK")
            self.assertEqual([e["status"] for e in json.loads(raw_j)["events"]],
                             ["initiated", "ringing", "in-progress", "completed"])

            st_tr, tr_raw = call_wsgi("/twilio/trace", method="GET", extra_headers={"QUERY_STRING": "callSid=CA-ST-1"})
            self.assertEqual(st_tr, "200 OK")
            tr = json.loads(tr_raw)
            self.assertEqual(tr["mode"], "MOCK")
            self.assertFalse(tr["live_calls_placed"])
            self.assertFalse(tr["signature_enforced"])
            self.assertTrue(tr["relay_twiml_preview_only"])
            self.assertEqual(len(tr["webhook_flow"]), 5)
            self.assertEqual(len(tr["status_events"]), 4)
            # Both TwiML documents must parse as valid XML.
            ET.fromstring(tr["gather_twiml"])
            ET.fromstring(tr["relay_twiml"])

        token = "secret-never-leak"
        with patch.dict(os.environ, {"TWILIO_AUTH_TOKEN": token, "PUBLIC_BASE_URL": "https://shop.example.com"}, clear=True):
            st_403, _ = call_wsgi("/voice/status", b"CallSid=CA-ST-2&CallStatus=ringing")
            self.assertTrue(st_403.startswith("403"))
            url = "https://shop.example.com/voice/status"
            sig = base64.b64encode(
                hmac.new(token.encode(), (url + "CallSidCA-ST-2CallStatusringing").encode(), hashlib.sha1).digest()
            ).decode()
            st_200, raw_200 = call_wsgi(
                "/voice/status",
                b"CallSid=CA-ST-2&CallStatus=ringing",
                extra_headers={"HTTP_X_TWILIO_SIGNATURE": sig},
            )
            self.assertEqual(st_200, "200 OK")
            self.assertEqual(json.loads(raw_200)["mode"], "LIVE")
            self.assertEqual(json.loads(raw_200)["source"], "twilio-signed")

            _, tr_live_raw = call_wsgi("/twilio/trace", method="GET", extra_headers={"QUERY_STRING": "callSid=CA-ST-2"})
            self.assertNotIn(token, tr_live_raw)
            tr_live = json.loads(tr_live_raw)
            self.assertEqual(tr_live["mode"], "LIVE")
            self.assertFalse(tr_live["relay_twiml_preview_only"])
            self.assertTrue(tr_live["signature_enforced"])
            self.assertIn("wss://shop.example.com/ws", tr_live["relay_twiml"])

    def test_relay_endpoint_reset_and_error_paths(self):
        status, body = call_wsgi("/relay", json.dumps({
            "callSid": "CA-RELAY-1", "type": "setup"
        }).encode())
        self.assertEqual(status, "200 OK")
        self.assertIsNone(json.loads(body)["response"])

        status, body = call_wsgi("/relay", json.dumps({
            "callSid": "CA-RELAY-1", "type": "prompt", "voicePrompt": "anna rendu kg arisi venum"
        }).encode())
        self.assertEqual(status, "200 OK")
        self.assertIn("120 rupees", json.loads(body)["response"]["token"])

        status, body = call_wsgi("/relay", json.dumps({
            "callSid": "CA-RELAY-1", "type": "dtmf", "digit": "3"
        }).encode())
        self.assertEqual(status, "200 OK")
        self.assertIn("udhaar", json.loads(body)["response"]["token"].lower())

        status, _ = call_wsgi("/relay", json.dumps({"callSid": "CA-RELAY-1"}).encode())
        self.assertTrue(status.startswith("400"))

        status, _ = call_wsgi("/relay", b"{not-json")
        self.assertTrue(status.startswith("400"))

        status, body = call_wsgi("/simulate/reset", json.dumps({"session": "CA-RELAY-1"}).encode())
        self.assertEqual(status, "200 OK")
        self.assertTrue(json.loads(body)["ok"])

        with patch.dict(os.environ, {"PUBLIC_BASE_URL": "ftp://invalid.example"}, clear=True):
            status, body = call_wsgi("/twiml")
            self.assertEqual(status, "200 OK")
            self.assertIn("<Gather", body)

        captured = {}
        env = {"PATH_INFO": "/simulate", "REQUEST_METHOD": "POST",
               "CONTENT_LENGTH": "not-an-int", "wsgi.input": io.BytesIO(b"")}
        b"".join(application(env, lambda s, h: captured.update(status=s)))
        self.assertTrue(captured["status"].startswith("400"))

    def test_simulator_page_mobile_layout_and_404(self):
        status, body = call_wsgi("/", method="GET")
        self.assertEqual(status, "200 OK")
        self.assertIn("Kadai Call", body)
        self.assertIn("DTMF 1", body)
        self.assertIn("Run 30s Demo", body)
        self.assertIn("Twilio proof", body)
        self.assertIn("/voice/status", body)
        self.assertIn("/twilio/trace", body)
        self.assertIn('id="ledgerDetails" open', body)
        self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', body)
        self.assertIn('/static/styles.css', body)
        self.assertIn('/static/app.js', body)
        self.assertIn('/favicon.svg', body)
        # Clean HTML hygiene: no giant inline style/script or inline handlers.
        self.assertNotIn("<style>", body)
        self.assertNotIn("onclick=", body)
        self.assertNotIn("onsubmit=", body)
        status, _ = call_wsgi("/nope", method="GET")
        self.assertTrue(status.startswith("404"))

    def test_static_assets_favicon_and_palette_hygiene(self):
        st_css, css = call_wsgi("/static/styles.css", method="GET")
        self.assertEqual(st_css, "200 OK")
        self.assertIn("min-height: 44px", css)
        self.assertIn("overflow-wrap: anywhere", css)
        self.assertNotIn("gradient(", css)
        # Strict warm-paper palette: no purple or blue hex/named colors (strip comments first).
        import re
        css_code = re.sub(r"/\*.*?\*/", "", css, flags=re.S).lower()
        for banned in ("purple", "indigo", "violet", "royalblue", "dodgerblue", "slateblue", "cornflowerblue", "rebeccapurple"):
            self.assertNotIn(banned, css_code)
        for hx in re.findall(r"#([0-9a-f]{3,6})\b", css_code):
            if len(hx) == 3:
                r, g, b = (int(c * 2, 16) for c in hx)
            elif len(hx) == 6:
                r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            else:
                continue
            self.assertFalse(b > r + 20 and b > g + 20, f"blue/purple hex found: #{hx}")

        st_js, js = call_wsgi("/static/app.js", method="GET")
        self.assertEqual(st_js, "200 OK")
        self.assertIn('"use strict"', js)
        self.assertNotIn("innerHTML", js)
        self.assertIn("/twilio/trace", js)
        self.assertIn("/voice/status", js)
        self.assertNotIn("live /voice/handle TwiML captured", js)
        self.assertNotIn("capture live SpeechResult TwiML", js)
        self.assertIn("no real call", js)
        self.assertIn("capturedHandleTwiml = twimlRes.ok", js)

        st_fav, fav = call_wsgi("/favicon.svg", method="GET")
        self.assertEqual(st_fav, "200 OK")
        self.assertIn("<svg", fav)
        st_ico, _ = call_wsgi("/favicon.ico", method="GET")
        self.assertEqual(st_ico, "200 OK")

        # Path traversal must 404.
        st_trav, _ = call_wsgi("/static/../server.py", method="GET")
        self.assertTrue(st_trav.startswith("404"))

    def test_catalog_health_demo_mode_get_voice_and_payload_limit(self):
        with patch.dict(os.environ, {}, clear=True):
            st_h, health_raw = call_wsgi("/health", method="GET")
            self.assertEqual(st_h, "200 OK")
            health = json.loads(health_raw)
            self.assertTrue(health["demo_mode"])
            self.assertFalse(health["twilio_signature_enforced"])

        st_c, cat_raw = call_wsgi("/catalog", method="GET")
        self.assertEqual(st_c, "200 OK")
        cat = json.loads(cat_raw)
        names = {item["name"] for item in cat["items"]}
        self.assertIn("rice", names)
        self.assertIn("milk", names)
        udhaar_names = {u["name"] for u in cat["udhaar"]}
        self.assertIn("ravi", udhaar_names)

        # GET /voice/handle reads QUERY_STRING cleanly.
        st_g, body_g = call_wsgi(
            "/voice/handle",
            method="GET",
            extra_headers={"QUERY_STRING": "CallSid=CA11&SpeechResult=paal+irukka"},
        )
        self.assertEqual(st_g, "200 OK")
        self.assertIn("stock", body_g.lower())

        # Oversized request body returns 413.
        captured = {}
        env = {
            "PATH_INFO": "/simulate",
            "REQUEST_METHOD": "POST",
            "CONTENT_LENGTH": str(70 * 1024),
            "wsgi.input": io.BytesIO(b""),
        }
        b"".join(application(env, lambda s, h: captured.update(status=s)))
        self.assertTrue(captured["status"].startswith("413"))

    def test_cli_demo_smoke(self):
        proc = subprocess.run(
            [sys.executable, "-m", "app.cli", "--demo"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("120 rupees", proc.stdout)

    def test_security_headers_and_hsts_on_https(self):
        st, headers, body = call_wsgi_full("/", method="GET")
        self.assertEqual(st, "200 OK")
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["Referrer-Policy"], "strict-origin-when-cross-origin")
        self.assertIn("camera=()", headers["Permissions-Policy"])
        self.assertEqual(headers["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertNotIn("Strict-Transport-Security", headers)
        # New neo-brutalist interactive centerpiece elements present.
        for marker in (
            "How One Call Moves Through the Shop",
            'id="traceTrack"',
            'id="tracePrevBtn"',
            'id="traceNextBtn"',
            'id="sectionStepper"',
            'id="whySection"',
            'id="pathsSection"',
        ):
            self.assertIn(marker, body)

        st_tls, headers_tls, _ = call_wsgi_full(
            "/health",
            method="GET",
            extra_headers={"wsgi.url_scheme": "https"},
        )
        self.assertEqual(st_tls, "200 OK")
        self.assertIn("max-age=31536000", headers_tls["Strict-Transport-Security"])

    def test_cors_allowlist_and_preflight(self):
        with patch.dict(os.environ, {"ALLOWED_ORIGINS": "https://allowed.example"}, clear=True):
            st_ok, h_ok, _ = call_wsgi_full(
                "/health",
                method="GET",
                extra_headers={"HTTP_ORIGIN": "https://allowed.example"},
            )
            self.assertEqual(st_ok, "200 OK")
            self.assertEqual(h_ok["Access-Control-Allow-Origin"], "https://allowed.example")
            self.assertEqual(h_ok["Vary"], "Origin")

            st_opt_ok, h_opt_ok, _ = call_wsgi_full(
                "/simulate",
                method="OPTIONS",
                extra_headers={"HTTP_ORIGIN": "https://allowed.example"},
            )
            self.assertEqual(st_opt_ok, "204 No Content")
            self.assertEqual(h_opt_ok["Access-Control-Allow-Origin"], "https://allowed.example")

            st_bad, h_bad, _ = call_wsgi_full(
                "/health",
                method="GET",
                extra_headers={"HTTP_ORIGIN": "https://evil.example"},
            )
            self.assertEqual(st_bad, "200 OK")
            self.assertNotIn("Access-Control-Allow-Origin", h_bad)

            st_opt_bad, _, _ = call_wsgi_full(
                "/simulate",
                method="OPTIONS",
                extra_headers={"HTTP_ORIGIN": "https://evil.example"},
            )
            self.assertTrue(st_opt_bad.startswith("403"))

    def test_rate_limiting_returns_429_with_retry_after(self):
        reset_rate_limits()
        try:
            with patch.dict(os.environ, {"RATE_LIMIT_MAX": "2"}, clear=True):
                h = {"REMOTE_ADDR": "203.0.113.10"}
                self.assertEqual(call_wsgi("/catalog", method="GET", extra_headers=h)[0], "200 OK")
                self.assertEqual(call_wsgi("/catalog", method="GET", extra_headers=h)[0], "200 OK")
                st_lim, lim_headers, lim_body = call_wsgi_full("/catalog", method="GET", extra_headers=h)
                self.assertTrue(st_lim.startswith("429"))
                self.assertIn("Retry-After", lim_headers)
                self.assertIn("rate limit", lim_body)
        finally:
            reset_rate_limits()

    def test_fail_closed_signature_empty_params_and_live_masking(self):
        STATUS_EVENTS.clear()
        token = "unit-test-dummy-val"
        # Missing PUBLIC_BASE_URL fails closed when TWILIO_AUTH_TOKEN is set.
        with patch.dict(os.environ, {"TWILIO_AUTH_TOKEN": token}, clear=True):
            st, _ = call_wsgi("/voice", b"CallSid=CA99")
            self.assertTrue(st.startswith("403"))

        # Empty-valued POST form params are preserved in signature calculation.
        base = "https://shop.example.com"
        url = base + "/voice/handle"
        body_bytes = b"CallSid=CA55&SpeechResult="
        sig = base64.b64encode(
            hmac.new(token.encode(), (url + "CallSidCA55SpeechResult").encode(), hashlib.sha1).digest()
        ).decode()
        with patch.dict(os.environ, {"TWILIO_AUTH_TOKEN": token, "PUBLIC_BASE_URL": base}, clear=True):
            st_ok, _ = call_wsgi(
                "/voice/handle",
                body_bytes,
                extra_headers={"HTTP_X_TWILIO_SIGNATURE": sig},
            )
            self.assertEqual(st_ok, "200 OK")

            # Live signed status event cannot be wiped by /simulate/reset and is masked in unfiltered trace.
            st_url = base + "/voice/status"
            st_sig = base64.b64encode(
                hmac.new(token.encode(), (st_url + "CallSidCA123456789CallStatusringing").encode(), hashlib.sha1).digest()
            ).decode()
            self.assertEqual(
                call_wsgi("/voice/status", b"CallSid=CA123456789&CallStatus=ringing",
                          extra_headers={"HTTP_X_TWILIO_SIGNATURE": st_sig})[0],
                "200 OK",
            )
            call_wsgi("/simulate/reset", json.dumps({"session": "CA123456789"}).encode())
            _, raw_trace = call_wsgi("/twilio/trace", method="GET")
            events = json.loads(raw_trace)["status_events"]
            self.assertTrue(any(e["call_sid"] == "***456789" for e in events))
            self.assertNotIn("CA123456789", raw_trace)

    def test_input_caps_url_validation_and_error_handling(self):
        # Deeply nested JSON returns 400 without 500 traceback.
        st_deep, _ = call_wsgi("/simulate", b"[" * 1200 + b"]" * 1200)
        self.assertTrue(st_deep.startswith("400"))

        # Overlong session ID with control chars is sanitized and bounded.
        st_reset, body_reset = call_wsgi(
            "/simulate/reset",
            json.dumps({"session": "abc\r\n" + "x" * 200}).encode(),
        )
        self.assertEqual(st_reset, "200 OK")
        cleaned = json.loads(body_reset)["session"]
        self.assertEqual(len(cleaned), MAX_ID_LEN)
        self.assertNotIn("\r", cleaned)
        self.assertNotIn("\n", cleaned)

        # URL helpers reject whitespace/control chars and userinfo '@'.
        self.assertIsNone(relay_ws_url("https://user:pass@shop.example.com"))
        self.assertIsNone(relay_ws_url("https://shop.example.com\r\nInjected"))
        with self.assertRaises(ValueError):
            conversation_relay_twiml("wss://user@shop.example.com/ws")
        with self.assertRaises(ValueError):
            conversation_relay_twiml("wss://shop.example.com/ws\n")

        # Unexpected exception returns safe 500 JSON without leaking traceback.
        with patch("app.server.SHOP.catalog", side_effect=RuntimeError("boom-secret-internal")):
            st_500, body_500 = call_wsgi("/catalog", method="GET")
            self.assertTrue(st_500.startswith("500"))
            self.assertNotIn("boom-secret-internal", body_500)
            self.assertNotIn("Traceback", body_500)
            self.assertEqual(json.loads(body_500), {"error": "internal server error"})


if __name__ == "__main__":
    unittest.main()
