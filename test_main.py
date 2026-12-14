"""Uji lokal. Semua panggilan keluar ke Gemini diganti dengan respons terkendali."""

import json
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from google.genai import errors

from main import app
from prompts import PROMPTS


class NotulaTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "nilai-uji-lokal"}))
        client = self.enterContext(patch("main.genai.Client"))
        self.generate = client.return_value.__enter__.return_value.models.generate_content
        self.web = self.enterContext(TestClient(app))
        self.minutes = {
            "ringkasan": "Tim membahas poster.",
            "keputusan": [],
            "tugas": [{"pekerjaan": "Buat poster", "penanggung_jawab": "Ida", "tenggat": None}],
            "pertanyaan_terbuka": [],
        }
        self.generate.return_value = SimpleNamespace(text=json.dumps(self.minutes))

    def send(self, **fields):
        return self.web.post("/analyze", json={"text": "  Ida akan membuat poster.  ", **fields})

    def test_default_prompt_and_response(self):
        response = self.send()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.minutes)
        args = self.generate.call_args.kwargs
        self.assertEqual(args["contents"], "Ida akan membuat poster.")
        self.assertEqual(args["config"].system_instruction, PROMPTS["C"])
        self.assertEqual(args["config"].response_mime_type, "application/json")
        self.assertEqual(set(args["config"].response_json_schema["required"]), set(self.minutes))

    def test_variants_keep_input_separate(self):
        for version, prompt in PROMPTS.items():
            self.assertEqual(self.send(prompt_version=version).status_code, 200)
            args = self.generate.call_args.kwargs
            self.assertEqual(args["config"].system_instruction, prompt)
            self.assertEqual(args["contents"], "Ida akan membuat poster.")

    def test_rejects_invalid_request_before_gemini(self):
        for fields in ({"text": ""}, {"text": "   "}, {"text": "x"*8001}, {"text": None},
                       {"prompt_version": "D"}, {"text": 25}, {"model": "lain"}):
            with self.subTest(fields=list(fields)):
                response = self.send(**fields)
                self.assertEqual(response.status_code, 422)
                self.assertNotIn("Ida", response.text)
        self.assertEqual(self.web.post("/analyze", json={}).status_code, 422)
        self.generate.assert_not_called()

    def test_missing_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": " "}):
            self.assertEqual(self.send().status_code, 503)
            self.generate.assert_not_called()

    def test_rejects_empty_or_malformed_output(self):
        for text in (None, "", "{", '{"tugas":[]}', json.dumps({**self.minutes, "ringkasan": "  "})):
            self.generate.return_value = SimpleNamespace(text=text)
            self.assertEqual(self.send().status_code, 502)

    def test_provider_errors_are_sanitized(self):
        for code, expected in [(400, 503), (403, 503), (404, 503), (429, 429), (500, 502)]:
            self.generate.side_effect = errors.APIError(code, {"error": {"message": "nilai-uji-lokal"}})
            response = self.send()
            self.assertEqual(response.status_code, expected)
            self.assertNotIn("nilai-uji-lokal", response.text)

    def test_timeout_and_network_failure(self):
        self.generate.side_effect = httpx.ReadTimeout("timeout")
        self.assertEqual(self.send().status_code, 504)
        self.generate.side_effect = httpx.ConnectError("offline")
        self.assertEqual(self.send().status_code, 502)

    def test_static_files_and_docs(self):
        for path in ("/", "/docs", "/static/app.js", "/static/style.css", "/static/folder.svg",
                     "/static/logo.svg", "/static/fonts/jakarta.woff2"):
            self.assertEqual(self.web.get(path).status_code, 200, path)
        self.assertIn("post", self.web.get("/openapi.json").json()["paths"]["/analyze"])
        for path in ("/.env", "/static/.env", "/hasil_uji.json", "/main.py"):
            self.assertEqual(self.web.get(path).status_code, 404, path)
        self.generate.assert_not_called()
