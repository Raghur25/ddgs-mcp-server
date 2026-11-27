import unittest
from unittest.mock import patch

from ddgs.exceptions import DDGSException

from server import MAX_RESULTS_LIMIT, _TIER_1_BACKEND, _TIER_2_BACKEND, search_web


class SearchWebTests(unittest.TestCase):
    def test_empty_query_is_rejected(self):
        self.assertIn("must not be empty", search_web("   "))

    def test_results_are_formatted(self):
        fake_results = [
            {"title": "MCP", "href": "https://modelcontextprotocol.io", "body": "Protocol"},
            {"title": "Docs", "href": "https://example.com", "body": ""},
        ]
        with patch("server.DDGS") as ddgs:
            inner = ddgs.return_value.__enter__.return_value
            inner.text.return_value = fake_results
            output = search_web("mcp")

        self.assertIn("1. MCP", output)
        self.assertIn("https://modelcontextprotocol.io", output)
        self.assertIn("2. Docs", output)
        inner.text.assert_called_once_with(
            "mcp", max_results=5, region="us-en", backend=_TIER_1_BACKEND
        )

    def test_max_results_is_clamped(self):
        with patch("server.DDGS") as ddgs:
            inner = ddgs.return_value.__enter__.return_value
            inner.text.return_value = []
            search_web("mcp", max_results=500)

        inner.text.assert_any_call(
            "mcp", max_results=MAX_RESULTS_LIMIT, region="us-en", backend=_TIER_1_BACKEND
        )
        inner.text.assert_any_call(
            "mcp", max_results=MAX_RESULTS_LIMIT, region="us-en", backend=_TIER_2_BACKEND
        )

    def test_falls_back_to_tier_two_when_tier_one_is_empty(self):
        fake_results = [{"title": "Fallback", "href": "https://example.com", "body": ""}]
        with patch("server.DDGS") as ddgs:
            inner = ddgs.return_value.__enter__.return_value
            inner.text.side_effect = [[], fake_results]
            output = search_web("mcp")

        self.assertIn("1. Fallback", output)
        self.assertEqual(inner.text.call_count, 2)

    def test_search_failure_is_reported(self):
        with patch("server.DDGS") as ddgs:
            inner = ddgs.return_value.__enter__.return_value
            inner.text.side_effect = DDGSException("rate limited")
            output = search_web("mcp")

        self.assertIn("Search failed", output)
        self.assertIn("rate limited", output)

    def test_no_results_message(self):
        with patch("server.DDGS") as ddgs:
            inner = ddgs.return_value.__enter__.return_value
            inner.text.return_value = []
            output = search_web("nothing-matches-this")

        self.assertIn("No results", output)


if __name__ == "__main__":
    unittest.main()
