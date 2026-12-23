import io
import json
import unittest
import urllib.error

from gas_tracker import (
    GasResult,
    fetch_all,
    fetch_chain,
    fetch_gas_price_wei,
    format_table,
    parse_gas_price_response,
    wei_to_gwei,
)


class ParseTests(unittest.TestCase):
    def test_parses_hex_result(self):
        # 0x12a05f200 = 5_000_000_000 wei = 5 gwei
        payload = {"jsonrpc": "2.0", "id": 1, "result": "0x12a05f200"}
        self.assertEqual(parse_gas_price_response(payload), 5_000_000_000)

    def test_wei_to_gwei(self):
        self.assertEqual(wei_to_gwei(5_000_000_000), 5.0)
        self.assertAlmostEqual(wei_to_gwei(1_500_000), 0.0015)

    def test_rpc_error_payload(self):
        payload = {"jsonrpc": "2.0", "id": 1,
                   "error": {"code": -32000, "message": "too many requests"}}
        with self.assertRaisesRegex(ValueError, "too many requests"):
            parse_gas_price_response(payload)

    def test_malformed_payloads(self):
        for payload in [None, [], {}, {"result": 123}, {"result": "5 gwei"},
                        {"result": "0xZZZ"}]:
            with self.assertRaises(ValueError):
                parse_gas_price_response(payload)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class FetchTests(unittest.TestCase):
    def test_fetch_with_mock_opener(self):
        seen = {}

        def opener(request, timeout=None):
            seen["url"] = request.full_url
            seen["body"] = json.loads(request.data.decode())
            return FakeResponse(json.dumps(
                {"jsonrpc": "2.0", "id": 1, "result": "0x77359400"}).encode())

        wei = fetch_gas_price_wei("https://example.invalid/rpc", opener=opener)
        self.assertEqual(wei, 2_000_000_000)
        self.assertEqual(seen["body"]["method"], "eth_gasPrice")

    def test_fallback_to_second_endpoint(self):
        calls = []

        def fetcher(endpoint, timeout=10.0):
            calls.append(endpoint)
            if "first" in endpoint:
                raise urllib.error.URLError("connection refused")
            return 3_000_000_000

        result = fetch_chain("BSC", ["https://first.example", "https://second.example"],
                             fetcher=fetcher)
        self.assertTrue(result.ok)
        self.assertEqual(result.gwei, 3.0)
        self.assertEqual(result.endpoint, "https://second.example")
        self.assertEqual(len(calls), 2)

    def test_all_endpoints_fail_reports_error_not_fake_value(self):
        def fetcher(endpoint, timeout=10.0):
            raise TimeoutError("timed out")

        result = fetch_chain("Polygon", ["https://a.example", "https://b.example"],
                             fetcher=fetcher)
        self.assertFalse(result.ok)
        self.assertIsNone(result.gwei)
        self.assertIn("timed out", result.error)
        self.assertIn("a.example", result.error)
        self.assertIn("b.example", result.error)

    def test_fetch_all_keeps_failed_chain_as_row(self):
        def fetcher(endpoint, timeout=10.0):
            if "bsc" in endpoint:
                return 1_000_000_000
            raise ConnectionError("down")

        results = fetch_all(
            {"BSC": ["https://bsc.example"], "Base": ["https://base.example"]},
            fetcher=fetcher,
        )
        self.assertEqual([r.chain for r in results], ["BSC", "Base"])
        self.assertTrue(results[0].ok)
        self.assertFalse(results[1].ok)


class FormatTests(unittest.TestCase):
    def test_table_shows_value_and_error_rows(self):
        table = format_table([
            GasResult(chain="BSC", gwei=1.0, endpoint="https://bsc.example"),
            GasResult(chain="Base", error="https://base.example: down"),
        ])
        self.assertIn("BSC", table)
        self.assertIn("1.0000", table)
        self.assertIn("ERROR", table)
        self.assertIn("down", table)


if __name__ == "__main__":
    unittest.main()
