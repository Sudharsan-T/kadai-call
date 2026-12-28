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

from app.server import application
from app.shop import Session, Shop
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
    out = b"".join(application(environ, lambda s, h: captured.update(status=s)))
    return captured["status"], out.decode()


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

        st_js, js = call_wsgi("/static/app.js", method="GET")
        self.assertEqual(st_js, "200 OK")
        self.assertIn('"use strict"', js)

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


if __name__ == "__main__":
    unittest.main()
