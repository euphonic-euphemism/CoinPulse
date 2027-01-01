"""Native Qt6 async DeFiLlama public API client (no API key required).

Endpoints used:
  - https://api.llama.fi/protocols
  - https://api.llama.fi/protocol/{slug}
  - https://api.llama.fi/v2/chains
  - https://api.llama.fi/v2/historicalChainTvl
  - https://api.llama.fi/v2/historicalChainTvl/{chain}
  - https://stablecoins.llama.fi/stablecoins?includePrices=true
  - https://yields.llama.fi/pools
"""

from __future__ import annotations

import json
import math
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import quote

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def parse_protocols(raw: Any) -> List[Dict[str, Any]]:
    """Normalize DeFiLlama /protocols JSON into sorted protocol records."""
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        tvl = _safe_float(item.get("tvl"))
        if tvl is None or tvl <= 0:
            continue
        cat = str(item.get("category") or "Other")
        # Skip CEX / Chain double-counted wrappers in default DeFi protocol ranking
        if cat in ("CEX", "Chain"):
            continue
        mcap = _safe_float(item.get("mcap"))
        chains_raw = item.get("chains")
        chains = [str(c) for c in chains_raw] if isinstance(chains_raw, list) else []
        out.append(
            {
                "id": str(item.get("id") or ""),
                "slug": str(item.get("slug") or item.get("name", "").lower().replace(" ", "-")),
                "name": str(item.get("name") or "Unknown"),
                "symbol": str(item.get("symbol") or "").upper(),
                "category": cat,
                "chains": chains,
                "tvl": tvl,
                "change_1d": _safe_float(item.get("change_1d")),
                "change_7d": _safe_float(item.get("change_7d")),
                "change_1h": _safe_float(item.get("change_1h")),
                "mcap": mcap,
                "mcap_tvl": (mcap / tvl) if (mcap and tvl > 0) else None,
                "gecko_id": str(item.get("gecko_id") or "").strip().lower(),
                "url": str(item.get("url") or ""),
            }
        )
    out.sort(key=lambda x: x["tvl"], reverse=True)
    return out


def parse_chains(raw: Any) -> List[Dict[str, Any]]:
    """Normalize DeFiLlama /v2/chains JSON into sorted chain records."""
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    total_tvl = 0.0
    for item in raw:
        if not isinstance(item, dict):
            continue
        tvl = _safe_float(item.get("tvl"))
        if tvl is None or tvl <= 0:
            continue
        total_tvl += tvl
        out.append(
            {
                "name": str(item.get("name") or "Unknown"),
                "symbol": str(item.get("tokenSymbol") or "").upper(),
                "gecko_id": str(item.get("gecko_id") or "").strip().lower(),
                "tvl": tvl,
                "share": 0.0,
            }
        )
    out.sort(key=lambda x: x["tvl"], reverse=True)
    if total_tvl > 0:
        for row in out:
            row["share"] = (row["tvl"] / total_tvl) * 100.0
    return out


def _extract_peg_usd(obj: Any) -> Optional[float]:
    if not isinstance(obj, dict):
        return _safe_float(obj)
    for key in ("peggedUSD", "peggedEUR", "peggedVAR"):
        if key in obj:
            v = _safe_float(obj[key])
            if v is not None:
                return v
    # Sum numeric values as fallback
    vals = [_safe_float(v) for v in obj.values()]
    nums = [v for v in vals if v is not None]
    return sum(nums) if nums else None


def parse_stablecoins(raw: Any) -> List[Dict[str, Any]]:
    """Normalize stablecoins.llama.fi/stablecoins JSON."""
    assets = raw.get("peggedAssets") if isinstance(raw, dict) else None
    if not isinstance(assets, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in assets:
        if not isinstance(item, dict):
            continue
        circ = _extract_peg_usd(item.get("circulating"))
        if circ is None or circ <= 0:
            continue
        prev_day = _extract_peg_usd(item.get("circulatingPrevDay"))
        prev_week = _extract_peg_usd(item.get("circulatingPrevWeek"))
        prev_month = _extract_peg_usd(item.get("circulatingPrevMonth"))
        chg_1d = ((circ - prev_day) / prev_day * 100.0) if (prev_day and prev_day > 0) else None
        chg_7d = ((circ - prev_week) / prev_week * 100.0) if (prev_week and prev_week > 0) else None
        chg_30d = ((circ - prev_month) / prev_month * 100.0) if (prev_month and prev_month > 0) else None
        out.append(
            {
                "id": str(item.get("id") or ""),
                "name": str(item.get("name") or "Unknown"),
                "symbol": str(item.get("symbol") or "").upper(),
                "gecko_id": str(item.get("gecko_id") or "").strip().lower(),
                "peg_type": str(item.get("pegType") or "peggedUSD").replace("pegged", ""),
                "peg_mechanism": str(item.get("pegMechanism") or ""),
                "price": _safe_float(item.get("price")),
                "circulating": circ,
                "change_1d": chg_1d,
                "change_7d": chg_7d,
                "change_30d": chg_30d,
            }
        )
    out.sort(key=lambda x: x["circulating"], reverse=True)
    return out


def parse_yields(raw: Any, *, min_tvl: float = 1_000_000.0, limit: int = 300) -> List[Dict[str, Any]]:
    """Normalize yields.llama.fi/pools JSON, filtering to reputable liquid pools."""
    rows = raw.get("data") if isinstance(raw, dict) else (raw if isinstance(raw, list) else None)
    if not isinstance(rows, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        tvl = _safe_float(item.get("tvlUsd"))
        apy = _safe_float(item.get("apy"))
        if tvl is None or tvl < min_tvl or apy is None or apy < 0 or apy > 5000:
            continue
        out.append(
            {
                "pool": str(item.get("pool") or ""),
                "project": str(item.get("project") or ""),
                "symbol": str(item.get("symbol") or "").upper(),
                "chain": str(item.get("chain") or ""),
                "tvl": tvl,
                "apy": apy,
                "apy_base": _safe_float(item.get("apyBase")) or 0.0,
                "apy_reward": _safe_float(item.get("apyReward")) or 0.0,
                "stablecoin": bool(item.get("stablecoin", False)),
                "il_risk": str(item.get("ilRisk") or "no").lower(),
            }
        )
    out.sort(key=lambda x: x["tvl"], reverse=True)
    return out[:limit]


def parse_historical_tvl(raw: Any) -> List[Dict[str, float]]:
    """Parse either /v2/historicalChainTvl array or /protocol/{slug} object."""
    series = None
    if isinstance(raw, list):
        series = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("tvl"), list):
            series = raw["tvl"]
    if not series:
        return []

    points: List[Dict[str, float]] = []
    for entry in series:
        if not isinstance(entry, dict):
            continue
        dt = _safe_float(entry.get("date"))
        val = _safe_float(entry.get("tvl"))
        if val is None:
            val = _safe_float(entry.get("totalLiquidityUSD"))
        if dt is not None and val is not None and val >= 0:
            ts_ms = dt * 1000.0 if dt < 1e12 else dt
            points.append({"t": ts_ms, "price": val})
    return points


class DefiLlamaClient(QObject):
    """Non-blocking Qt6 client with TTL caching for DeFiLlama's free public APIs."""

    protocolsReady = pyqtSignal(list)
    chainsReady = pyqtSignal(list)
    stablecoinsReady = pyqtSignal(list)
    yieldsReady = pyqtSignal(list)
    tvlHistoryReady = pyqtSignal(str, str, list, dict)  # key, title, points, meta
    errorOccurred = pyqtSignal(str, str)  # section, message

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)
        self._active_replies: Set[QNetworkReply] = set()
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self.tvl_by_gecko_id: Dict[str, Tuple[str, float]] = {}  # gecko_id -> (label, tvl)

    def _get_cached(self, key: str, ttl_sec: float) -> Optional[Any]:
        entry = self._cache.get(key)
        if entry and (time.time() - entry[0]) < ttl_sec:
            return entry[1]
        return None

    def _set_cached(self, key: str, value: Any) -> None:
        self._cache[key] = (time.time(), value)

    def _http_get_json(
        self,
        url_str: str,
        on_success: Callable[[Any], None],
        on_error: Callable[[str], None],
        timeout_ms: int = 18_000,
    ) -> None:
        req = QNetworkRequest(QUrl(url_str))
        req.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "CoinPulse-Qt6/1.1",
        )
        req.setRawHeader(b"Accept", b"application/json")
        req.setTransferTimeout(timeout_ms)
        reply = self._nam.get(req)
        self._active_replies.add(reply)

        def _done() -> None:
            self._active_replies.discard(reply)
            try:
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    on_error(reply.errorString())
                    return
                raw = bytes(reply.readAll()).decode("utf-8", errors="replace")
                data = json.loads(raw)
                on_success(data)
            except Exception as exc:
                on_error(str(exc))
            finally:
                reply.deleteLater()

        reply.finished.connect(_done)

    def fetch_protocols(self, *, force: bool = False) -> None:
        if not force:
            cached = self._get_cached("protocols", 300.0)
            if cached is not None:
                self.protocolsReady.emit(cached)
                return

        def _ok(data: Any) -> None:
            rows = parse_protocols(data)
            for p in rows:
                gid = p["gecko_id"]
                if gid and gid not in self.tvl_by_gecko_id:
                    self.tvl_by_gecko_id[gid] = (f"{p['name']} TVL", p["tvl"])
            self._set_cached("protocols", rows)
            self.protocolsReady.emit(rows)

        self._http_get_json(
            "https://api.llama.fi/protocols",
            _ok,
            lambda err: self.errorOccurred.emit("protocols", err),
        )

    def fetch_chains(self, *, force: bool = False) -> None:
        if not force:
            cached = self._get_cached("chains", 300.0)
            if cached is not None:
                self.chainsReady.emit(cached)
                return

        def _ok(data: Any) -> None:
            rows = parse_chains(data)
            for ch in rows:
                gid = ch["gecko_id"]
                if gid:
                    # Prefer chain TVL for L1/L2 native tokens (e.g. ETH, SOL, SUI)
                    self.tvl_by_gecko_id[gid] = (f"{ch['name']} TVL", ch["tvl"])
            self._set_cached("chains", rows)
            self.chainsReady.emit(rows)

        self._http_get_json(
            "https://api.llama.fi/v2/chains",
            _ok,
            lambda err: self.errorOccurred.emit("chains", err),
        )

    def fetch_stablecoins(self, *, force: bool = False) -> None:
        if not force:
            cached = self._get_cached("stablecoins", 300.0)
            if cached is not None:
                self.stablecoinsReady.emit(cached)
                return

        def _ok(data: Any) -> None:
            rows = parse_stablecoins(data)
            self._set_cached("stablecoins", rows)
            self.stablecoinsReady.emit(rows)

        self._http_get_json(
            "https://stablecoins.llama.fi/stablecoins?includePrices=true",
            _ok,
            lambda err: self.errorOccurred.emit("stablecoins", err),
        )

    def fetch_yields(self, *, force: bool = False) -> None:
        if not force:
            cached = self._get_cached("yields", 300.0)
            if cached is not None:
                self.yieldsReady.emit(cached)
                return

        def _ok(data: Any) -> None:
            rows = parse_yields(data)
            self._set_cached("yields", rows)
            self.yieldsReady.emit(rows)

        self._http_get_json(
            "https://yields.llama.fi/pools",
            _ok,
            lambda err: self.errorOccurred.emit("yields", err),
            timeout_ms=25_000,
        )

    def fetch_global_tvl_history(self, *, force: bool = False) -> None:
        key = "global"
        if not force:
            cached = self._get_cached(f"hist:{key}", 600.0)
            if cached is not None:
                self.tvlHistoryReady.emit(key, "All Chains DeFi TVL", cached, {})
                return

        def _ok(data: Any) -> None:
            pts = parse_historical_tvl(data)
            self._set_cached(f"hist:{key}", pts)
            self.tvlHistoryReady.emit(key, "All Chains DeFi TVL", pts, {})

        self._http_get_json(
            "https://api.llama.fi/v2/historicalChainTvl",
            _ok,
            lambda err: self.errorOccurred.emit("history", err),
        )

    def fetch_chain_tvl_history(self, chain_name: str) -> None:
        key = f"chain:{chain_name}"
        cached = self._get_cached(f"hist:{key}", 600.0)
        if cached is not None:
            self.tvlHistoryReady.emit(key, f"{chain_name} TVL", cached, {"chain": chain_name})
            return

        def _ok(data: Any) -> None:
            pts = parse_historical_tvl(data)
            self._set_cached(f"hist:{key}", pts)
            self.tvlHistoryReady.emit(key, f"{chain_name} TVL", pts, {"chain": chain_name})

        self._http_get_json(
            f"https://api.llama.fi/v2/historicalChainTvl/{quote(chain_name)}",
            _ok,
            lambda err: self.errorOccurred.emit("history", err),
        )

    def fetch_protocol_tvl_history(self, slug: str, name: str) -> None:
        key = f"protocol:{slug}"
        cached = self._get_cached(f"hist:{key}", 600.0)
        if cached is not None:
            pts, meta = cached
            self.tvlHistoryReady.emit(key, f"{name} TVL", pts, meta)
            return

        def _ok(data: Any) -> None:
            pts = parse_historical_tvl(data)
            meta: Dict[str, Any] = {}
            if isinstance(data, dict):
                curr_chains = data.get("currentChainTvls")
                if isinstance(curr_chains, dict):
                    # Filter out borrowed/staking/pool2 compound keys for clean chain breakdown
                    clean = {
                        str(k): float(v)
                        for k, v in curr_chains.items()
                        if "-" not in str(k)
                        and str(k) not in ("borrowed", "staking", "pool2", "treasury", "offers", "vesting")
                        and _safe_float(v)
                        and float(v) > 0
                    }
                    meta["chain_tvls"] = sorted(clean.items(), key=lambda kv: kv[1], reverse=True)[:6]
                meta["description"] = str(data.get("description") or "")
            self._set_cached(f"hist:{key}", (pts, meta))
            self.tvlHistoryReady.emit(key, f"{name} TVL", pts, meta)

        self._http_get_json(
            f"https://api.llama.fi/protocol/{quote(slug)}",
            _ok,
            lambda err: self.errorOccurred.emit("history", err),
        )
