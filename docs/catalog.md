# Freqtrade strategy catalog — historical comparison

Source: [freqtrade/freqtrade-strategies](https://github.com/freqtrade/freqtrade-strategies), pinned commit `f3340ce11f5bdf62f598522e64d1f5638eaa13f5`. The catalog code was not modified or redistributed in this repository.

Bybit spot; BTC/ETH/SOL; simulated starting capital 1000 USDT; 100 USDT per position; max 3 concurrent positions; 0.15% fee per side. Two separate historical windows, 2026-06-01 to 2026-09-01 and 2026-09-01 to 2026-11-29. These are exploratory backtests, not an independent prospective study.

| Strategy | Trades A | Return A | Trades B | Return B |
|---|---:|---:|---:|---:|
| hlhb | 7 | 1.04% | 10 | -0.11% |
| mabStra | 45 | 3.07% | 37 | -12.64% |
| MultiMa | 26 | 6.78% | 17 | -6.40% |
| Bandtastic | 451 | -8.34% | 422 | -17.33% |
| SwingHighToSky | 36 | 0.70% | 79 | -7.93% |
| Strategy001 | 103 | -1.87% | 94 | -12.04% |
| Strategy002 | 16 | 0.69% | 25 | -3.15% |
| Strategy003 | 39 | 0.46% | 42 | -1.16% |
| Strategy004 | 68 | 0.04% | 64 | -7.12% |
| Strategy005 | 52 | -2.58% | 47 | -9.61% |

All 20 catalog tests completed. None showed a positive result in both windows. NFI's extended 40-pair risk-profile results are not directly comparable with this three-pair catalog. The dashboard reproduces these aggregate values; no private trade history is included.
