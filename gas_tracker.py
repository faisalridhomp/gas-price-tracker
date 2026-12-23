"""Fetch current gas prices from public JSON-RPC endpoints.

Queries ``eth_gasPrice`` on BSC, Ethereum, Polygon and Base, trying a
short list of public endpoints per chain. A chain that cannot be
reached is reported as an error row — never silently dropped and
never filled with a guessed value.

Standard library only. Public endpoints are rate-limited and may be
down; that is exactly what the per-chain error reporting is for.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

# Public, keyless endpoints. Order matters: tried left to right.
CHAINS: dict[str, list[str]] = {
    "Ethereum": [
        "https://ethereum-rpc.publicnode.com",
        "https://eth.llamarpc.com",
        "https://rpc.ankr.com/eth",
    ],
    "BSC": [
        "https://bsc-dataseed.binance.org",
        "https://bsc-rpc.publicnode.com",
        "https://rpc.ankr.com/bsc",
    ],
    "Polygon": [
        "https://polygon-rpc.com",
        "https://polygon-bor-rpc.publicnode.com",
        "https://rpc.ankr.com/polygon",
    ],
    "Base": [
        "https://mainnet.base.org",
        "https://base-rpc.publicnode.com",
        "https://rpc.ankr.com/base",
    ],
}


@dataclass
class GasResult:
    chain: str
    gwei: float | None = None
    endpoint: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.gwei is not None


def wei_to_gwei(wei: int) -> float:
    return wei / 1_000_000_000


def parse_gas_price_response(payload) -> int:
    """Extract wei from a JSON-RPC ``eth_gasPrice`` response payload.

    Raises ValueError with a human-readable reason on RPC errors or
    malformed payloads.
    """
    if not isinstance(payload, dict):
        raise ValueError(f"unexpected response type: {type(payload).__name__}")
    if "error" in payload and payload["error"] is not None:
        error = payload["error"]
        message = error.get("message", error) if isinstance(error, dict) else error
        raise ValueError(f"RPC error: {message}")
    result = payload.get("result")
    if not isinstance(result, str) or not result.startswith("0x"):
        raise ValueError(f"missing/invalid result field: {result!r}")
    try:
        return int(result, 16)
    except ValueError:
        raise ValueError(f"result is not hex: {result!r}") from None


def fetch_gas_price_wei(endpoint: str, timeout: float = 10.0, opener=None) -> int:
    """One ``eth_gasPrice`` call. ``opener`` is injectable for tests."""
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []}
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "gas-price-tracker/1.0"},
    )
    open_fn = opener or urllib.request.urlopen
    with open_fn(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return parse_gas_price_response(payload)


def fetch_chain(chain: str, endpoints: list[str], timeout: float = 10.0,
                fetcher=fetch_gas_price_wei) -> GasResult:
    """Try each endpoint in order; report the last error if all fail."""
    errors = []
    for endpoint in endpoints:
        try:
            wei = fetcher(endpoint, timeout=timeout)
            return GasResult(chain=chain, gwei=wei_to_gwei(wei), endpoint=endpoint)
        except Exception as exc:  # network, HTTP, JSON, RPC — all per-endpoint
            errors.append(f"{endpoint}: {exc}")
    return GasResult(chain=chain, error="; ".join(errors) or "no endpoints configured")


def fetch_all(chains: dict[str, list[str]] | None = None,
              timeout: float = 10.0, fetcher=fetch_gas_price_wei) -> list[GasResult]:
    return [
        fetch_chain(chain, endpoints, timeout=timeout, fetcher=fetcher)
        for chain, endpoints in (chains or CHAINS).items()
    ]


def format_table(results: list[GasResult]) -> str:
    lines = [f"{'Chain':<10} {'Gas (gwei)':>12}  Source"]
    lines.append("-" * 72)
    for result in results:
        if result.ok:
            lines.append(f"{result.chain:<10} {result.gwei:>12.4f}  {result.endpoint}")
        else:
            lines.append(f"{result.chain:<10} {'ERROR':>12}  {result.error}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Show current eth_gasPrice (gwei) for BSC/Ethereum/Polygon/Base "
                    "from public RPC endpoints."
    )
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="per-endpoint timeout in seconds (default 10)")
    parser.add_argument("--chain", action="append", choices=list(CHAINS),
                        help="only query this chain (repeatable)")
    args = parser.parse_args(argv)

    chains = {name: CHAINS[name] for name in args.chain} if args.chain else CHAINS
    results = fetch_all(chains, timeout=args.timeout)
    print(format_table(results))
    # Exit non-zero only if every chain failed, so scripts can tell
    # "partial data" apart from "no data at all".
    return 0 if any(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
