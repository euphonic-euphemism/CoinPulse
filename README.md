# CoinPulse (Qt6)

A native **Qt6 (PyQt6)** desktop cryptocurrency tracker with sub-second real-time WebSocket prices, custom interactive charts, portfolio P&L tracking, and price alerts.

## Features

- **True Real-Time Streaming (`QtWebSockets`)**:
  - Primary live ticker stream from **Coinbase Exchange WebSocket** (`wss://ws-feed.exchange.coinbase.com`)
  - Secondary / failover live stream from **Kraken WebSocket v2** (`wss://ws.kraken.com/v2`)
  - Live green/red tick flash animations and real-time ticks/sec indicator
- **Add Any Coin (`Ctrl+K`)**:
  - 45 curated major coins with instant search and one-click quick-add chips
  - Live **CoinGecko** search to track virtually any cryptocurrency in existence
- **Interactive Live Chart (`QPainter`)**:
  - Timeframes: `1H`, `24H`, `7D`, `30D`, `1Y`
  - Hover crosshair with exact price & timestamp tooltip, open-price reference line, and live tick updates
- **Portfolio Tracking & Price Alerts**:
  - Optional holdings quantity & average buy price for live Portfolio Value and Unrealized P&L
  - Above/below price alerts with instant notification banner & chime
  - Persistent watchlist, holdings, alerts, and preferences (`~/.config/CoinPulse/state.json`)
- **Multi-Currency & Themes**:
  - Convert prices seamlessly between `USD`, `EUR`, `GBP`, `JPY`, `CAD`, and `AUD`
  - Obsidian Dark and Clean Light themes

## Running

```bash
./run.sh
```

Or directly:

```bash
python3.14 main.py
```

## Shortcuts

- `Ctrl+K` / `Ctrl+N` — Add a new cryptocurrency
- `Ctrl+F` — Filter your watchlist
- `F5` — Force refresh market data & chart
- Double-click any coin (or click the **Holdings** column) — Edit holdings & average buy price
- Right-click any coin — Pin, Edit Holdings, Set Price Alert, or Remove
