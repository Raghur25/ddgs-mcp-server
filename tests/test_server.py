import unittest
from unittest.mock import patch

from server import search_web


class SearchWebTests(unittest.TestCase):
    def test_empty_query_is_rejected(self):
        self.assertIn("must not be empty", search_web("   "))

    def test_results_are_formatted(self):
        fake_results = [
            {"title": "MCP", "href": "https://modelcontextprotocol.io", "body": "Protocol"},
            {"title": "Docs", "href": "https://example.com", "body": ""},
        ]
        with patch("server.DDGS") as ddgs:
            ddgs.return_value.text.return_value = fake_results
            output = search_web("mcp")

        self.assertIn("1. MCP", output)
        self.assertIn("https://modelcontextprotocol.io", output)
        self.assertIn("2. Docs", output)

    def test_max_results_is_clamped(self):
        with patch("server.DDGS") as ddgs:
            ddgs.return_value.text.return_value = []
            search_web("mcp", max_results=500)

        ddgs.return_value.text.assert_called_once_with("mcp", max_results=10, region="us-en")

    def test_search_failure_is_reported(self):
        with patch("server.DDGS") as ddgs:
            ddgs.return_value.text.side_effect = RuntimeError("rate limited")
            output = search_web("mcp")

        self.assertIn("Search failed", output)
        self.assertIn("rate limited", output)

    def test_no_results_message(self):
        with patch("server.DDGS") as ddgs:
            ddgs.return_value.text.return_value = []
            output = search_web("nothing-matches-this")

        self.assertIn("No results", output)


if __name__ == "__main__":
    unittest.main()
