import os
import unittest
from unittest.mock import patch, MagicMock
from app.assistant import summarize
from app.demo import scenario
from app.engine import analyze

class AssistantTests(unittest.TestCase):
    def test_remote_endpoint_rejected(self):
        with patch.dict(os.environ, {"LOCAL_LLM_URL":"https://example.com/v1", "LOCAL_LLM_MODEL":"test"}):
            with self.assertRaises(ValueError):
                summarize(analyze(scenario())[0])

    def test_unknown_policy_rejected(self):
        response = MagicMock()
        response.json.return_value = {"choices":[{"message":{"content":'{"summary":"Check","policy_codes":["FAKE"]}'}}]}
        with patch.dict(os.environ, {"LOCAL_LLM_URL":"http://127.0.0.1:1234/v1", "LOCAL_LLM_MODEL":"test"}), \
             patch("app.assistant.httpx.Client") as client:
            client.return_value.__enter__.return_value.post.return_value = response
            with self.assertRaises(ValueError):
                summarize(analyze(scenario())[0])
