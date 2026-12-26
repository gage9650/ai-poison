import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from email.message import Message

from tools.genrank_client import GenRankClient, GenRankAPIError


class FakeQuota:
    def __init__(self):
        self.calls = []

    def reserve(self, **kwargs):
        self.calls.append(kwargs)


class FakeResponse:
    status = 200

    def __init__(self, body, headers=None):
        self._body = body
        self.headers = headers or {}

    def read(self, size=-1):
        return self._body[:size]


class GenRankClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.quota = FakeQuota()
        self.calls = []
        self.delays = []

    def tearDown(self):
        self.temp.cleanup()

    def client(self, opener):
        return GenRankClient(
            "test-key-not-real",
            self.quota,
            Path(self.temp.name),
            opener=opener,
            sleep=self.delays.append,
        )

    def test_requires_language_and_reserves_before_http(self):
        client = self.client(lambda request, timeout: FakeResponse(b'{"ok":true}'))
        with self.assertRaises(ValueError):
            client.get_json("/categories", params={})
        self.assertEqual(self.quota.calls, [])
        self.assertEqual(client.get_json("/categories", params={"language": "ko"}), {"ok": True})
        self.assertEqual(len(self.quota.calls), 1)
        self.assertEqual(self.quota.calls[0]["request_count"], 1)

    def test_sends_etag_and_reuses_cached_body_on_304(self):
        calls = []

        def opener(request, timeout):
            calls.append(request)
            if len(calls) == 1:
                return FakeResponse(b'{"version":1}', {"ETag": '"v1"'})
            self.assertEqual(request.get_header("If-none-match"), '"v1"')
            raise HTTPError(request.full_url, 304, "Not Modified", Message(), None)

        client = self.client(opener)
        params = {"language": "ko"}
        self.assertEqual(client.get_json("/categories", params=params), {"version": 1})
        self.assertEqual(client.get_json("/categories", params=params), {"version": 1})
        self.assertEqual(len(self.quota.calls), 2)

    def test_retries_429_only_after_retry_after_and_reserves_each_request(self):
        calls = []

        def opener(request, timeout):
            calls.append(request)
            if len(calls) == 1:
                headers = Message()
                headers["Retry-After"] = "2"
                raise HTTPError(request.full_url, 429, "Too Many Requests", headers, None)
            return FakeResponse(b'{"ok":true}')

        client = self.client(opener)
        result = client.get_json("/categories", params={"language": "ko"})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(self.delays, [2.0])
        self.assertEqual(len(self.quota.calls), 2)

    def test_rejects_oversized_response(self):
        client = GenRankClient(
            "test-key-not-real", self.quota, Path(self.temp.name),
            opener=lambda request, timeout: FakeResponse(b'{"long":"123456"}'),
            max_response_bytes=5,
        )
        with self.assertRaises(GenRankAPIError) as caught:
            client.get_json("/categories", params={"language": "ko"})
        self.assertEqual(caught.exception.code, "RESPONSE_TOO_LARGE")

    def test_does_not_expose_key_in_error(self):
        def opener(request, timeout):
            raise HTTPError(request.full_url, 401, "Unauthorized", Message(), None)

        client = self.client(opener)
        with self.assertRaises(GenRankAPIError) as caught:
            client.get_json("/categories", params={"language": "ko"})
        self.assertNotIn("test-key-not-real", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
