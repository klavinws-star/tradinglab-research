# NFI Risk8 · методология

Freqtrade 2026.10; NostalgiaForInfinityX8, upstream commit ee2f746b4b5722de4704bef5c025ffeb94ca06b1. Bybit spot, 5m, 40 пар, виртуальный капитал 1000 USDT, 100 USDT на позицию, до 3 позиций, position_adjustment_enable=false, stoploss=-0.08. Stoploss не гарантирует максимальный убыток.

Получите upstream по указанному commit, установите Freqtrade указанной версии, загрузите публичные исторические данные 5m/15m/1h/4h/1d с достаточным warmup. Используйте конфигурацию без ключей.

```bash
freqtrade backtesting --config config/risk8.example.json --strategy NostalgiaForInfinityX8 --strategy-path /path/to/upstream --datadir /path/to/history --timerange 20260601-20261129 --fee 0.0015 --cache none
```

Повторите с 0.003 и 0.006. Сравните с cash и buy-and-hold; учтите спред, ликвидность, survivorship bias, warmup и смещение будущих данных. Результаты README получены в исходном стенде, а не повторным запуском публичной редакции. Исторический набор может отличаться от доступного сегодня. Lookahead-analysis выявил смещение, необходима повторная проверка и forward-validation. Не запускайте trade/live.
