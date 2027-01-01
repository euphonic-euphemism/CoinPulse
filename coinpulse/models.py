"""Application data models, Qt signal store, and JSON persistence."""

from __future__ import annotations

import json
import math
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QObject, QStandardPaths, pyqtSignal

from .catalog import (
    COIN_CATALOG,
    DEFAULT_FX_RATES,
    DEFAULT_WATCHLIST_IDS,
    find_catalog_coin,
    hash_color,
)


@dataclass
class CoinItem:
    id: str
    symbol: str
    name: str
    color: str = "#38BDF8"
    coinbase: Optional[str] = None
    kraken: Optional[str] = None
    category: str = "Crypto"
    holdings: float = 0.0
    avg_cost: float = 0.0
    pinned: bool = False
    added_at: float = field(default_factory=time.time)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CoinItem":
        return cls(
            id=str(data["id"]),
            symbol=str(data["symbol"]).upper(),
            name=str(data.get("name", data["symbol"])),
            color=str(data.get("color") or hash_color(str(data["symbol"]))),
            coinbase=data.get("coinbase"),
            kraken=data.get("kraken"),
            category=str(data.get("category") or "Crypto"),
            holdings=float(data.get("holdings") or 0.0),
            avg_cost=float(data.get("avg_cost") or 0.0),
            pinned=bool(data.get("pinned", False)),
            added_at=float(data.get("added_at") or time.time()),
        )


@dataclass
class QuoteData:
    price: Optional[float] = None
    prev_price: Optional[float] = None
    open_24h: Optional[float] = None
    change_24h: Optional[float] = None
    high_24h: Optional[float] = None
    low_24h: Optional[float] = None
    volume_24h: Optional[float] = None
    market_cap: Optional[float] = None
    rank: Optional[int] = None
    best_bid: Optional[float] = None
    best_ask: Optional[float] = None
    sparkline: List[float] = field(default_factory=list)
    source: str = ""
    last_tick_dir: str = ""  # "up" | "down" | ""
    ws_updated_at: float = 0.0
    updated_at: float = 0.0
    tick_count: int = 0


@dataclass
class PriceAlert:
    id: str
    coin_id: str
    symbol: str
    condition: str  # "above" | "below"
    target_price: float
    triggered: bool = False
    triggered_price: Optional[float] = None
    created_at: float = field(default_factory=time.time)
    triggered_at: Optional[float] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PriceAlert":
        return cls(
            id=str(data["id"]),
            coin_id=str(data["coin_id"]),
            symbol=str(data["symbol"]).upper(),
            condition=str(data.get("condition", "above")),
            target_price=float(data["target_price"]),
            triggered=bool(data.get("triggered", False)),
            triggered_price=(
                float(data["triggered_price"])
                if data.get("triggered_price") is not None
                else None
            ),
            created_at=float(data.get("created_at") or time.time()),
            triggered_at=(
                float(data["triggered_at"])
                if data.get("triggered_at") is not None
                else None
            ),
        )


class AppStore(QObject):
    watchlistChanged = pyqtSignal(str, str)  # action, coin_id
    quoteUpdated = pyqtSignal(str, bool)  # coin_id, is_live_tick
    alertsChanged = pyqtSignal()
    alertTriggered = pyqtSignal(object)  # PriceAlert
    prefsChanged = pyqtSignal(str)
    fxUpdated = pyqtSignal()
    connectionChanged = pyqtSignal(str, str, int)  # status, label, ticks_per_sec

    def __init__(self, state_path: Optional[Path] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        if state_path is not None:
            self._state_path = state_path
        else:
            cfg_dir = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppConfigLocation
            )
            base = Path(cfg_dir) if cfg_dir else (Path.home() / ".config" / "coinpulse")
            self._state_path = base / "state.json"

        self.watchlist: List[CoinItem] = []
        self.alerts: List[PriceAlert] = []
        self.quotes: Dict[str, QuoteData] = {}
        self.fx_rates: Dict[str, float] = dict(DEFAULT_FX_RATES)
        self.prefs: Dict[str, Any] = {
            "currency": "USD",
            "theme": "dark",
            "sort_by": "default",
            "sort_dir": "desc",
        }
        self.connection_status: str = "connecting"
        self.connection_label: str = "Connecting..."
        self.ticks_per_sec: int = 0

        self._load_state()

    def _load_state(self) -> None:
        loaded = False
        if self._state_path.exists():
            try:
                raw = json.loads(self._state_path.read_text(encoding="utf-8"))
                wl = raw.get("watchlist", [])
                if isinstance(wl, list) and wl:
                    self.watchlist = [CoinItem.from_dict(item) for item in wl]
                    loaded = True
                al = raw.get("alerts", [])
                if isinstance(al, list):
                    self.alerts = [PriceAlert.from_dict(a) for a in al]
                pr = raw.get("prefs", {})
                if isinstance(pr, dict):
                    self.prefs.update(pr)
            except Exception:
                loaded = False

        if not loaded:
            now = time.time()
            for idx, cid in enumerate(DEFAULT_WATCHLIST_IDS):
                entry = find_catalog_coin(cid)
                if entry:
                    self.watchlist.append(
                        CoinItem(
                            id=entry["id"],
                            symbol=entry["symbol"],
                            name=entry["name"],
                            color=entry["color"],
                            coinbase=entry["coinbase"],
                            kraken=entry["kraken"],
                            category=entry.get("category", "Crypto"),
                            added_at=now + idx * 0.001,
                        )
                    )

    def save_state(self) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "watchlist": [asdict(c) for c in self.watchlist],
                "alerts": [asdict(a) for a in self.alerts],
                "prefs": self.prefs,
            }
            self._state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

    def set_pref(self, key: str, value: Any) -> None:
        if self.prefs.get(key) == value:
            return
        self.prefs[key] = value
        self.save_state()
        self.prefsChanged.emit(key)

    def set_fx_rates(self, rates: Dict[str, float]) -> None:
        self.fx_rates.update(rates)
        self.fxUpdated.emit()

    def set_connection(self, status: str, label: str, ticks_per_sec: int) -> None:
        self.connection_status = status
        self.connection_label = label
        self.ticks_per_sec = ticks_per_sec
        self.connectionChanged.emit(status, label, ticks_per_sec)

    def get_coin(self, coin_id: str) -> Optional[CoinItem]:
        for c in self.watchlist:
            if c.id == coin_id:
                return c
        return None

    def get_coin_by_symbol(self, symbol: str) -> Optional[CoinItem]:
        sym = (symbol or "").upper()
        for c in self.watchlist:
            if c.symbol.upper() == sym:
                return c
        return None

    def has_coin(self, coin_id: str) -> bool:
        return self.get_coin(coin_id) is not None

    def add_coin(
        self,
        coin_id: str,
        symbol: str,
        name: str,
        *,
        color: Optional[str] = None,
        coinbase: Any = "__auto__",
        kraken: Any = "__auto__",
        category: str = "Crypto",
        holdings: float = 0.0,
        avg_cost: float = 0.0,
    ) -> bool:
        cid = coin_id.strip().lower()
        sym = symbol.strip().upper()
        if not cid or not sym:
            return False

        existing = self.get_coin(cid)
        if existing:
            if holdings > 0:
                existing.holdings = holdings
                if avg_cost > 0:
                    existing.avg_cost = avg_cost
                self.save_state()
                self.watchlistChanged.emit("update", cid)
            return False

        cat = find_catalog_coin(cid) or find_catalog_coin(sym)
        cb_pair = (
            (cat["coinbase"] if cat else f"{sym}-USD")
            if coinbase == "__auto__"
            else coinbase
        )
        kr_pair = (
            (cat["kraken"] if cat else f"{sym}/USD")
            if kraken == "__auto__"
            else kraken
        )

        item = CoinItem(
            id=cid,
            symbol=sym,
            name=name or (cat["name"] if cat else sym),
            color=color or (cat["color"] if cat else hash_color(sym)),
            coinbase=cb_pair,
            kraken=kr_pair,
            category=category or (cat["category"] if cat else "Crypto"),
            holdings=max(0.0, float(holdings or 0.0)),
            avg_cost=max(0.0, float(avg_cost or 0.0)),
        )
        self.watchlist.append(item)
        self.save_state()
        self.watchlistChanged.emit("add", cid)
        return True

    def remove_coin(self, coin_id: str) -> bool:
        for i, c in enumerate(self.watchlist):
            if c.id == coin_id:
                self.watchlist.pop(i)
                self.save_state()
                self.watchlistChanged.emit("remove", coin_id)
                return True
        return False

    def toggle_pin(self, coin_id: str) -> None:
        coin = self.get_coin(coin_id)
        if not coin:
            return
        coin.pinned = not coin.pinned
        self.save_state()
        self.watchlistChanged.emit("pin", coin_id)

    def update_holdings(self, coin_id: str, holdings: float, avg_cost: float) -> None:
        coin = self.get_coin(coin_id)
        if not coin:
            return
        coin.holdings = max(0.0, float(holdings))
        coin.avg_cost = max(0.0, float(avg_cost))
        self.save_state()
        self.watchlistChanged.emit("holdings", coin_id)

    def get_quote(self, coin_id: str) -> QuoteData:
        q = self.quotes.get(coin_id)
        if q is None:
            q = QuoteData()
            self.quotes[coin_id] = q
        return q

    def update_quote(
        self,
        coin_id: str,
        *,
        price: Optional[float] = None,
        open_24h: Optional[float] = None,
        change_24h: Optional[float] = None,
        high_24h: Optional[float] = None,
        low_24h: Optional[float] = None,
        volume_24h: Optional[float] = None,
        market_cap: Optional[float] = None,
        rank: Optional[int] = None,
        best_bid: Optional[float] = None,
        best_ask: Optional[float] = None,
        sparkline: Optional[List[float]] = None,
        source: Optional[str] = None,
        is_live_tick: bool = False,
    ) -> None:
        q = self.get_quote(coin_id)
        now = time.time()

        if price is not None and math.isfinite(price) and price > 0:
            if is_live_tick and q.price is not None and price != q.price:
                q.last_tick_dir = "up" if price > q.price else "down"
            q.prev_price = q.price if q.price is not None else price
            q.price = price
            if is_live_tick and q.sparkline:
                q.sparkline[-1] = price

        if open_24h is not None and math.isfinite(open_24h) and open_24h > 0:
            q.open_24h = open_24h

        if change_24h is not None and math.isfinite(change_24h):
            q.change_24h = change_24h
        elif q.open_24h and q.open_24h > 0 and q.price is not None:
            q.change_24h = ((q.price - q.open_24h) / q.open_24h) * 100.0

        if high_24h is not None and math.isfinite(high_24h) and high_24h > 0:
            q.high_24h = high_24h
        if low_24h is not None and math.isfinite(low_24h) and low_24h > 0:
            q.low_24h = low_24h
        if volume_24h is not None and math.isfinite(volume_24h) and volume_24h >= 0:
            q.volume_24h = volume_24h
        if market_cap is not None and math.isfinite(market_cap) and market_cap >= 0:
            q.market_cap = market_cap
        if rank is not None:
            q.rank = rank
        if best_bid is not None and math.isfinite(best_bid) and best_bid > 0:
            q.best_bid = best_bid
        if best_ask is not None and math.isfinite(best_ask) and best_ask > 0:
            q.best_ask = best_ask
        if sparkline:
            q.sparkline = list(sparkline)
        if source:
            q.source = source
        if is_live_tick:
            q.ws_updated_at = now
            q.tick_count += 1
        q.updated_at = now

        if q.price is not None:
            self._check_alerts(coin_id, q.price)

        self.quoteUpdated.emit(coin_id, is_live_tick)

    def add_alert(self, coin_id: str, symbol: str, condition: str, target_price: float) -> PriceAlert:
        alert = PriceAlert(
            id=f"al_{uuid.uuid4().hex[:8]}",
            coin_id=coin_id,
            symbol=symbol.upper(),
            condition=condition,
            target_price=float(target_price),
        )
        self.alerts.insert(0, alert)
        self.save_state()
        self.alertsChanged.emit()
        return alert

    def remove_alert(self, alert_id: str) -> None:
        self.alerts = [a for a in self.alerts if a.id != alert_id]
        self.save_state()
        self.alertsChanged.emit()

    def _check_alerts(self, coin_id: str, price: float) -> None:
        changed = False
        for alert in self.alerts:
            if alert.triggered or alert.coin_id != coin_id:
                continue
            hit = (
                (alert.condition == "above" and price >= alert.target_price)
                or (alert.condition == "below" and price <= alert.target_price)
            )
            if hit:
                alert.triggered = True
                alert.triggered_at = time.time()
                alert.triggered_price = price
                changed = True
                self.alertTriggered.emit(alert)
        if changed:
            self.save_state()
            self.alertsChanged.emit()

    def portfolio_summary(self) -> Dict[str, Any]:
        total_value = 0.0
        total_cost = 0.0
        change_24h_usd = 0.0
        holdings_count = 0
        best: Optional[Tuple[CoinItem, float]] = None
        worst: Optional[Tuple[CoinItem, float]] = None

        for coin in self.watchlist:
            q = self.quotes.get(coin.id)
            if not q:
                continue
            if q.change_24h is not None and math.isfinite(q.change_24h):
                if best is None or q.change_24h > best[1]:
                    best = (coin, q.change_24h)
                if worst is None or q.change_24h < worst[1]:
                    worst = (coin, q.change_24h)
            if coin.holdings > 0 and q.price is not None:
                holdings_count += 1
                val = coin.holdings * q.price
                total_value += val
                if coin.avg_cost > 0:
                    total_cost += coin.holdings * coin.avg_cost
                if q.change_24h is not None and (1.0 + q.change_24h / 100.0) > 0:
                    prev_val = val / (1.0 + q.change_24h / 100.0)
                    change_24h_usd += val - prev_val

        prev_total = total_value - change_24h_usd
        change_24h_pct = (change_24h_usd / prev_total * 100.0) if prev_total > 0 else 0.0
        pnl_usd = (total_value - total_cost) if total_cost > 0 else None
        pnl_pct = ((total_value - total_cost) / total_cost * 100.0) if total_cost > 0 else None

        return {
            "total_value": total_value,
            "total_cost": total_cost,
            "change_24h_usd": change_24h_usd,
            "change_24h_pct": change_24h_pct,
            "pnl_usd": pnl_usd,
            "pnl_pct": pnl_pct,
            "holdings_count": holdings_count,
            "best": best,
            "worst": worst,
        }
