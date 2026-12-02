# Validation protocol

The research edition distinguishes software correctness from strategy validity.

| Gate | State | Evidence |
|---|---|---|
| Offline unit tests | Passed | 27 tests at initial publication |
| Historical fee sensitivity | Measured | Three commission scenarios, 40 pairs |
| Lookahead analysis | Blocked | 1 entry and 3 exits flagged, 7 signals examined |
| Independent prospective validation | Not established | Requires forward data and frozen settings |
| Live deployment | Not approved | No live credentials, no order execution workflow |

## What to verify next

1. Reproduce the lookahead flag using the pinned upstream commit, identical timerange and configuration. Separate potential execution-model differences from indicator leakage.
2. Repeat recursive analysis across warmup lengths and verify the information timestamp of all features.
3. Freeze the universe, strategy and cost assumptions before evaluating a new period; compare against cash and matched-exposure buy-and-hold.
4. Record prospective bid/ask quotes and simulated fills; test missing quotes, liquidity and fees.
5. Evaluate uncertainty, capital utilization and maximum loss, including delisted assets where historical data is available.

The observed returns are historical outputs, not estimates of future performance. The unit tests validate parts of the research code, not profitability. The fee-stress metrics are aggregate simulated observations, not live account data.

## Source and export boundaries

NFI is external GPL-3.0 software and is intentionally not vendored. The published configuration and documentation describe a research profile. The public project does not include historical raw datasets, serialized models, private market feeds or account state. The original workspace remains separate.
