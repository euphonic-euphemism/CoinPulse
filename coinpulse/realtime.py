"""Native Qt6 Real-Time WebSocket + Async REST Price Engine.

Streams sub-second ticker updates via QWebSocket from:
  1. Coinbase Exchange (wss://ws-feed.exchange.coinbase.com)
  2. Kraken Public WS v2 (wss://ws.kraken.com/v2)

Enriches market caps, 7-day sparklines, coin search, and historical charts via
QNetworkAccessManager against Coinbase REST & CoinGecko public APIs.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set
from urllib.parse import quote

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWebSockets import QWebSocket

from .models import AppStore, CoinItem


class RealtimeEngine(QObject):
    searchResultsReady = pyqtSignal(str, list)  # query, results
    historyReady = pyqtSignal(str, str, list, str)  # coin_id, range_key, points, source

    def __init__(self, store: AppStore, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._nam = QNetworkAccessManager(self)

        # Coinbase WebSocket
        self._cb_ws = QWebSocket()
        self._cb_ws.connected.connect(self._on_cb_connected)
        self._cb_ws.disconnected.connect(self._on_cb_disconnected)
        self._cb_ws.textMessageReceived.connect(self._on_cb_message)
        self._cb_connected = False
        self._cb_subscribed: Set[str] = set()
        self._cb_retry = 0
        self._cb_reconnect_timer = QTimer(self)
        self._cb_reconnect_timer.setSingleShot(True)
        self._cb_reconnect_timer.timeout.connect(self._connect_coinbase)

        # Kraken WebSocket v2
        self._kr_ws = QWebSocket()
        self._kr_ws.connected.connect(self._on_kr_connected)
        self._kr_ws.disconnected.connect(self._on_kr_disconnected)
        self._kr_ws.textMessageReceived.connect(self._on_kr_message)
        self._kr_connected = False
        self._kr_subscribed: Set[str] = set()
        self._kr_retry = 0
        self._kr_reconnect_timer = QTimer(self)
        self._kr_reconnect_timer.setSingleShot(True)
        self._kr_reconnect_timer.timeout.connect(self._connect_kraken)

        # Periodic REST enrichment (sparklines, market caps, non-WS coins)
        self._markets_timer = QTimer(self)
        self._markets_timer.timeout.connect(self._on_markets_poll)

        # Ticks-per-second telemetry timer
        self._tick_counter = 0
        self._last_rest_ok = 0.0
        self._tps_timer = QTimer(self)
        self._tps_timer.timeout.connect(self._on_tps_tick)

        self._running = False
        self._history_cache: Dict[str, tuple[float, List[Dict[str, float]], str]] = {}
        self._active_replies: Set[QNetworkReply] = set()

        self.store.watchlistChanged.connect(self._on_watchlist_changed)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._fetch_fx()
        self.fetch_fast_tickers()
        self.fetch_markets()
        self._connect_coinbase()
        self._connect_kraken()
        self._markets_timer.start(35_000)
        self._tps_timer.start(1000)

    def stop(self) -> None:
        self._running = False
        self._markets_timer.stop()
        self._tps_timer.stop()
        self._cb_reconnect_timer.stop()
        self._kr_reconnect_timer.stop()
        self._cb_ws.close()
        self._kr_ws.close()

    def _on_watchlist_changed(self, action: str, coin_id: str) -> None:
        if action in ("add", "remove"):
            self._sync_coinbase_subs()
            self._sync_kraken_subs()
        if action == "add":
            coin = self.store.get_coin(coin_id)
            if coin:
                self.fetch_fast_tickers([coin])
                self.fetch_markets([coin_id])

    # ---------- HTTP Helper ----------
    def _http_get_json(
        self,
        url_str: str,
        on_success: Callable[[Any], None],
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        req = QNetworkRequest(QUrl(url_str))
        req.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "CoinPulse-Qt6/1.0",
        )
        req.setRawHeader(b"Accept", b"application/json")
        req.setTransferTimeout(9000)
        reply = self._nam.get(req)
        self._active_replies.add(reply)

        def _done() -> None:
            self._active_replies.discard(reply)
            try:
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    if on_error:
                        on_error(reply.errorString())
                    return
                raw = bytes(reply.readAll()).decode("utf-8", errors="replace")
                data = json.loads(raw)
                on_success(data)
            except Exception as exc:
                if on_error:
                    on_error(str(exc))
            finally:
                reply.deleteLater()

        reply.finished.connect(_done)

    # ---------- FX Rates ----------
    def _fetch_fx(self) -> None:
        def _ok(data: Any) -> None:
            rates = data.get("rates") if isinstance(data, dict) else None
            if isinstance(rates, dict):
                picked = {
                    k: float(rates[k])
                    for k in ("USD", "EUR", "GBP", "JPY", "CAD", "AUD")
                    if k in rates
                }
                if picked:
                    picked["USD"] = 1.0
                    self.store.set_fx_rates(picked)

        self._http_get_json("https://open.er-api.com/v6/latest/USD", _ok)

    # ---------- Fast Initial Coinbase REST Hydration ----------
    def fetch_fast_tickers(self, subset: Optional[List[CoinItem]] = None) -> None:
        coins = subset if subset is not None else list(self.store.watchlist)
        for coin in coins:
            pair = coin.coinbase
            if not pair:
                continue
            url = f"https://api.exchange.coinbase.com/products/{quote(pair)}/stats"
            cid = coin.id

            def _make_cb(target_id: str) -> Callable[[Any], None]:
                def _ok(data: Any) -> None:
                    if not isinstance(data, dict):
                        return
                    try:
                        last = float(data.get("last", 0))
                        open_p = float(data.get("open", 0))
                        high_p = float(data.get("high", 0))
                        low_p = float(data.get("low", 0))
                        vol_base = float(data.get("volume", 0))
                    except (TypeError, ValueError):
                        return
                    if last <= 0:
                        return
                    self._last_rest_ok = time.time()
                    q = self.store.get_quote(target_id)
                    has_fresh_ws = (time.time() - q.ws_updated_at) < 10.0
                    self.store.update_quote(
                        target_id,
                        price=None if has_fresh_ws else last,
                        open_24h=open_p if open_p > 0 else None,
                        high_24h=high_p if high_p > 0 else None,
                        low_24h=low_p if low_p > 0 else None,
                        volume_24h=(vol_base * last) if vol_base > 0 else None,
                        source=q.source if has_fresh_ws else "Coinbase REST",
                        is_live_tick=False,
                    )
                return _ok

            self._http_get_json(url, _make_cb(cid))

    # ---------- CoinGecko Markets (Sparklines, Market Caps, Non-WS Coins) ----------
    def fetch_markets(self, subset_ids: Optional[List[str]] = None) -> None:
        ids = subset_ids if subset_ids is not None else [c.id for c in self.store.watchlist]
        if not ids:
            return
        joined = quote(",".join(ids[:100]))
        url = (
            "https://api.coingecko.com/api/v3/coins/markets"
            f"?vs_currency=usd&ids={joined}&order=market_cap_desc"
            "&per_page=100&page=1&sparkline=true&price_change_percentage=24h"
        )

        def _ok(data: Any) -> None:
            if not isinstance(data, list):
                return
            self._last_rest_ok = time.time()
            now = time.time()
            for item in data:
                cid = str(item.get("id", "")).lower()
                if not cid or not self.store.has_coin(cid):
                    continue
                q = self.store.get_quote(cid)
                has_fresh_ws = (now - q.ws_updated_at) < 15.0
                spark = (item.get("sparkline_in_7d") or {}).get("price") or []
                self.store.update_quote(
                    cid,
                    price=None if has_fresh_ws else item.get("current_price"),
                    change_24h=(
                        None
                        if (has_fresh_ws and q.open_24h)
                        else item.get("price_change_percentage_24h")
                    ),
                    high_24h=None if q.high_24h else item.get("high_24h"),
                    low_24h=None if q.low_24h else item.get("low_24h"),
                    volume_24h=item.get("total_volume"),
                    market_cap=item.get("market_cap"),
                    rank=item.get("market_cap_rank"),
                    sparkline=spark if len(spark) >= 2 else None,
                    source=q.source if has_fresh_ws else "CoinGecko",
                    is_live_tick=False,
                )

        self._http_get_json(url, _ok)

    def _on_markets_poll(self) -> None:
        self.fetch_markets()
        if not self._cb_connected and not self._kr_connected:
            self.fetch_fast_tickers()

    # ---------- CoinGecko Live Search (Add Any Coin) ----------
    def search_coins(self, query: str) -> None:
        q = query.strip()
        if not q:
            self.searchResultsReady.emit("", [])
            return
        url = f"https://api.coingecko.com/api/v3/search?query={quote(q)}"

        def _ok(data: Any) -> None:
            coins = data.get("coins", []) if isinstance(data, dict) else []
            results = []
            for c in coins[:20]:
                results.append(
                    {
                        "id": str(c.get("id", "")),
                        "symbol": str(c.get("symbol", "")).upper(),
                        "name": str(c.get("name", "")),
                        "rank": c.get("market_cap_rank"),
                    }
                )
            self.searchResultsReady.emit(q, results)

        self._http_get_json(url, _ok, lambda _: self.searchResultsReady.emit(q, []))

    # ---------- Historical Chart Data (Coinbase Candles -> CoinGecko Fallback) ----------
    def fetch_history(self, coin: CoinItem, range_key: str) -> None:
        cache_key = f"{coin.id}:{range_key}"
        now = time.time()
        ttl = 20.0 if range_key == "1h" else 60.0
        cached = self._history_cache.get(cache_key)
        if cached and (now - cached[0]) < ttl:
            self.historyReady.emit(coin.id, range_key, cached[1], cached[2])
            return

        if coin.coinbase:
            self._fetch_coinbase_candles(coin, range_key, cache_key)
        else:
            self._fetch_coingecko_history(coin, range_key, cache_key)

    def _fetch_coinbase_candles(self, coin: CoinItem, range_key: str, cache_key: str) -> None:
        cfg = {
            "1h": (60, 3600),
            "24h": (300, 86400),
            "7d": (3600, 86400 * 7),
            "30d": (21600, 86400 * 30),
            "1y": (86400, 86400 * 300),
        }.get(range_key, (300, 86400))
        granularity, span = cfg
        now_dt = datetime.now(timezone.utc)
        start_dt = datetime.fromtimestamp(now_dt.timestamp() - span, tz=timezone.utc)
        url = (
            f"https://api.exchange.coinbase.com/products/{quote(coin.coinbase or '')}/candles"
            f"?granularity={granularity}"
            f"&start={quote(start_dt.isoformat())}"
            f"&end={quote(now_dt.isoformat())}"
        )

        def _ok(data: Any) -> None:
            if isinstance(data, list) and len(data) >= 2:
                # Coinbase format: [time, low, high, open, close, volume], newest first
                points = [
                    {"t": float(c[0]) * 1000.0, "price": float(c[4])}
                    for c in reversed(data)
                    if len(c) >= 5
                ]
                self._history_cache[cache_key] = (time.time(), points, "Coinbase")
                self.historyReady.emit(coin.id, range_key, points, "Coinbase")
            else:
                self._fetch_coingecko_history(coin, range_key, cache_key)

        self._http_get_json(
            url,
            _ok,
            lambda _: self._fetch_coingecko_history(coin, range_key, cache_key),
        )

    def _fetch_coingecko_history(self, coin: CoinItem, range_key: str, cache_key: str) -> None:
        days = {"1h": "1", "24h": "1", "7d": "7", "30d": "30", "1y": "365"}.get(range_key, "1")
        url = (
            f"https://api.coingecko.com/api/v3/coins/{quote(coin.id)}/market_chart"
            f"?vs_currency=usd&days={days}"
        )

        def _ok(data: Any) -> None:
            prices = data.get("prices", []) if isinstance(data, dict) else []
            if range_key == "1h" and prices:
                cutoff = (time.time() - 3600) * 1000.0
                recent = [p for p in prices if p[0] >= cutoff]
                if len(recent) >= 2:
                    prices = recent
            points = [{"t": float(p[0]), "price": float(p[1])} for p in prices if len(p) >= 2]
            if points:
                self._history_cache[cache_key] = (time.time(), points, "CoinGecko")
            self.historyReady.emit(coin.id, range_key, points, "CoinGecko")

        self._http_get_json(
            url,
            _ok,
            lambda _: self.historyReady.emit(coin.id, range_key, [], "Unavailable"),
        )

    # ---------- Coinbase WebSocket ----------
    def _connect_coinbase(self) -> None:
        if not self._running:
            return
        self._cb_ws.open(QUrl("wss://ws-feed.exchange.coinbase.com"))

    def _on_cb_connected(self) -> None:
        self._cb_connected = True
        self._cb_retry = 0
        self._cb_subscribed.clear()
        self._sync_coinbase_subs()
        self._sync_kraken_subs()
        self._emit_connection(self._tick_counter)

    def _on_cb_disconnected(self) -> None:
        self._cb_connected = False
        self._cb_subscribed.clear()
        self._sync_kraken_subs()
        self._emit_connection(0)
        if self._running:
            delay = min(30_000, int(1500 * (1.6 ** self._cb_retry)))
            self._cb_retry += 1
            self._cb_reconnect_timer.start(delay)

    def _sync_coinbase_subs(self) -> None:
        if not self._cb_connected:
            return
        desired = {c.coinbase for c in self.store.watchlist if c.coinbase}
        to_sub = sorted(desired - self._cb_subscribed)
        to_unsub = sorted(self._cb_subscribed - desired)
        if to_unsub:
            self._cb_ws.sendTextMessage(
                json.dumps({"type": "unsubscribe", "product_ids": to_unsub, "channels": ["ticker"]})
            )
            self._cb_subscribed.difference_update(to_unsub)
        if to_sub:
            self._cb_ws.sendTextMessage(
                json.dumps({"type": "subscribe", "product_ids": to_sub, "channels": ["ticker"]})
            )
            self._cb_subscribed.update(to_sub)

    def _on_cb_message(self, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except Exception:
            return
        if msg.get("type") != "ticker":
            return
        product_id = msg.get("product_id", "")
        if "-" not in product_id:
            return
        symbol = product_id.split("-")[0]
        coin = self.store.get_coin_by_symbol(symbol)
        if not coin:
            return
        try:
            price = float(msg.get("price", 0))
        except (TypeError, ValueError):
            return
        if price <= 0:
            return

        def _f(key: str) -> Optional[float]:
            try:
                v = float(msg[key])
                return v if v > 0 else None
            except (KeyError, TypeError, ValueError):
                return None

        vol_base = _f("volume_24h")
        self._tick_counter += 1
        self.store.update_quote(
            coin.id,
            price=price,
            open_24h=_f("open_24h"),
            high_24h=_f("high_24h"),
            low_24h=_f("low_24h"),
            volume_24h=(vol_base * price) if vol_base else None,
            best_bid=_f("best_bid"),
            best_ask=_f("best_ask"),
            source="Coinbase WS",
            is_live_tick=True,
        )

    # ---------- Kraken WebSocket v2 ----------
    def _connect_kraken(self) -> None:
        if not self._running:
            return
        self._kr_ws.open(QUrl("wss://ws.kraken.com/v2"))

    def _on_kr_connected(self) -> None:
        self._kr_connected = True
        self._kr_retry = 0
        self._kr_subscribed.clear()
        self._sync_kraken_subs()
        self._emit_connection(self._tick_counter)

    def _on_kr_disconnected(self) -> None:
        self._kr_connected = False
        self._kr_subscribed.clear()
        self._emit_connection(0)
        if self._running:
            delay = min(30_000, int(2000 * (1.6 ** self._kr_retry)))
            self._kr_retry += 1
            self._kr_reconnect_timer.start(delay)

    def _sync_kraken_subs(self) -> None:
        if not self._kr_connected:
            return
        desired: Set[str] = set()
        for c in self.store.watchlist:
            if c.kraken and (not self._cb_connected or not c.coinbase):
                desired.add(c.kraken)
        to_sub = sorted(desired - self._kr_subscribed)
        to_unsub = sorted(self._kr_subscribed - desired)
        if to_unsub:
            self._kr_ws.sendTextMessage(
                json.dumps({"method": "unsubscribe", "params": {"channel": "ticker", "symbol": to_unsub}})
            )
            self._kr_subscribed.difference_update(to_unsub)
        if to_sub:
            self._kr_ws.sendTextMessage(
                json.dumps({"method": "subscribe", "params": {"channel": "ticker", "symbol": to_sub}})
            )
            self._kr_subscribed.update(to_sub)

    def _on_kr_message(self, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except Exception:
            return
        if msg.get("channel") != "ticker" or not isinstance(msg.get("data"), list):
            return
        now = time.time()
        for item in msg["data"]:
            sym_pair = str(item.get("symbol", ""))
            if "/" not in sym_pair:
                continue
            base = sym_pair.split("/")[0]
            coin = self.store.get_coin_by_symbol(base)
            if not coin:
                continue
            try:
                price = float(item.get("last", 0))
            except (TypeError, ValueError):
                return
            if price <= 0:
                continue
            existing = self.store.get_quote(coin.id)
            if existing.source == "Coinbase WS" and (now - existing.ws_updated_at) < 3.0:
                continue
            vol = item.get("volume")
            self._tick_counter += 1
            self.store.update_quote(
                coin.id,
                price=price,
                change_24h=float(item["change_pct"]) if item.get("change_pct") is not None else None,
                high_24h=float(item["high"]) if item.get("high") else None,
                low_24h=float(item["low"]) if item.get("low") else None,
                volume_24h=(float(vol) * price) if vol else None,
                best_bid=float(item["bid"]) if item.get("bid") else None,
                best_ask=float(item["ask"]) if item.get("ask") else None,
                source="Kraken WS",
                is_live_tick=True,
            )

    # ---------- Telemetry ----------
    def _on_tps_tick(self) -> None:
        tps = self._tick_counter
        self._tick_counter = 0
        self._emit_connection(tps)

    def _emit_connection(self, tps: int) -> None:
        providers = []
        if self._cb_connected:
            providers.append("Coinbase")
        if self._kr_connected:
            providers.append("Kraken")
        if providers:
            label = f"Live · {' + '.join(providers)}"
            if tps > 0:
                label += f" · {tps}/s"
            self.store.set_connection("live", label, tps)
        elif (time.time() - self._last_rest_ok) < 90.0:
            self.store.set_connection("polling", "Live · REST Sync", 0)
        else:
            self.store.set_connection("connecting", "Connecting...", 0)
