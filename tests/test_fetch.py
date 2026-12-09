import tempfile
import unittest
import urllib.error
from pathlib import Path

from specialist_router import fetch

ENTRY = {"key": "c/x", "links": {"repo": "https://github.com/Org/Repo.git", "home": "https://example.org"}}


class Fetch(unittest.TestCase):
    def test_code_hosts_are_asked_for_the_raw_readme(self):
        self.assertEqual(fetch.page_urls(ENTRY)[0], "https://raw.githubusercontent.com/Org/Repo/HEAD/README.md")

    def test_a_page_is_downloaded_once(self):
        calls = []
        get = lambda url: calls.append(url) or "text"
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual((fetch.page(ENTRY, d, get), fetch.page(ENTRY, d, get), len(calls)), ("text", "text", 1))

    def test_a_missing_page_is_remembered_as_empty(self):
        def get(url):
            raise urllib.error.HTTPError(url, 404, "no", {}, None)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fetch.page(ENTRY, d, get), "")

    def test_a_network_error_is_not_remembered_as_no_page(self):
        def down(url):
            raise urllib.error.URLError("no route")
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(fetch.page(ENTRY, d, down))
            self.assertEqual(fetch.page(ENTRY, d, lambda url: "text"), "text")

    def test_a_server_error_is_not_remembered_as_no_page(self):
        def broken(url):
            raise urllib.error.HTTPError(url, 503, "no", {}, None)
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(fetch.page(ENTRY, d, broken))
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_importing_does_not_patch_name_lookup_and_the_patch_ends_with_the_fetch(self):
        import socket
        original = socket.getaddrinfo
        self.assertIs(original, fetch._resolve)
        with fetch.ipv4_first():
            self.assertIsNot(socket.getaddrinfo, original)
            with fetch.ipv4_first():
                pass
            self.assertIsNot(socket.getaddrinfo, original)
        self.assertIs(socket.getaddrinfo, original)


if __name__ == "__main__":
    unittest.main()
