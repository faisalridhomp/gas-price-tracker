# gas-price-tracker

Current `eth_gasPrice` (in gwei) for Ethereum, BSC, Polygon and Base,
from public keyless JSON-RPC endpoints. Pure Python, standard
library only.

Each chain has a short list of public endpoints, tried in order. If
every endpoint for a chain fails, that chain shows an `ERROR` row
with the per-endpoint reasons — never a silently dropped chain and
never a guessed value. Exit code is 0 if at least one chain
answered, 1 if all failed.

## Usage

```bash
python3 gas_tracker.py
python3 gas_tracker.py --chain BSC --chain Base
python3 gas_tracker.py --timeout 5
```

Actual output from a local run on 2026-12-23 (values change every
block; note Polygon fell back to its second endpoint because the
first one failed):

```
Chain        Gas (gwei)  Source
------------------------------------------------------------------------
Ethereum         0.0747  https://ethereum-rpc.publicnode.com
BSC              0.0500  https://bsc-dataseed.binance.org
Polygon        275.0000  https://polygon-bor-rpc.publicnode.com
Base             0.0060  https://mainnet.base.org
```

As a library:

```python
from gas_tracker import fetch_all, format_table

print(format_table(fetch_all()))
```

## Tests

```bash
python3 -m unittest -v
```

9 tests with mocked transports (no network): hex parsing, RPC error
payloads, malformed responses, endpoint fallback, all-endpoints-down
reporting, and table formatting.

## Limitations

- `eth_gasPrice` only — no EIP-1559 `maxFeePerGas` /
  `maxPriorityFeePerGas` estimation, no history or percentiles.
- Public endpoints are rate-limited and come and go; some that used
  to be keyless now require an API key. That is handled as a
  per-chain error, but the endpoint lists may need occasional
  refreshing.
- Chains are queried sequentially, so worst case runtime is
  `chains × endpoints × timeout`.
