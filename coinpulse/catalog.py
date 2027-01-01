"""Curated cryptocurrency catalog and formatting utilities."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

COIN_CATALOG: List[Dict[str, Any]] = [
    {"id": "bitcoin", "symbol": "BTC", "name": "Bitcoin", "color": "#F7931A", "coinbase": "BTC-USD", "kraken": "BTC/USD", "category": "Layer 1"},
    {"id": "ethereum", "symbol": "ETH", "name": "Ethereum", "color": "#627EEA", "coinbase": "ETH-USD", "kraken": "ETH/USD", "category": "Layer 1"},
    {"id": "solana", "symbol": "SOL", "name": "Solana", "color": "#14F195", "coinbase": "SOL-USD", "kraken": "SOL/USD", "category": "Layer 1"},
    {"id": "ripple", "symbol": "XRP", "name": "XRP", "color": "#00AAE4", "coinbase": "XRP-USD", "kraken": "XRP/USD", "category": "Payments"},
    {"id": "dogecoin", "symbol": "DOGE", "name": "Dogecoin", "color": "#C2A633", "coinbase": "DOGE-USD", "kraken": "DOGE/USD", "category": "Meme"},
    {"id": "chainlink", "symbol": "LINK", "name": "Chainlink", "color": "#2A5ADA", "coinbase": "LINK-USD", "kraken": "LINK/USD", "category": "Oracle"},
    {"id": "cardano", "symbol": "ADA", "name": "Cardano", "color": "#2B6CB0", "coinbase": "ADA-USD", "kraken": "ADA/USD", "category": "Layer 1"},
    {"id": "avalanche-2", "symbol": "AVAX", "name": "Avalanche", "color": "#E84142", "coinbase": "AVAX-USD", "kraken": "AVAX/USD", "category": "Layer 1"},
    {"id": "sui", "symbol": "SUI", "name": "Sui", "color": "#4DA2FF", "coinbase": "SUI-USD", "kraken": "SUI/USD", "category": "Layer 1"},
    {"id": "polkadot", "symbol": "DOT", "name": "Polkadot", "color": "#E6007A", "coinbase": "DOT-USD", "kraken": "DOT/USD", "category": "Layer 0"},
    {"id": "litecoin", "symbol": "LTC", "name": "Litecoin", "color": "#345D9D", "coinbase": "LTC-USD", "kraken": "LTC/USD", "category": "Payments"},
    {"id": "uniswap", "symbol": "UNI", "name": "Uniswap", "color": "#FF007A", "coinbase": "UNI-USD", "kraken": "UNI/USD", "category": "DeFi"},
    {"id": "aave", "symbol": "AAVE", "name": "Aave", "color": "#B6509E", "coinbase": "AAVE-USD", "kraken": "AAVE/USD", "category": "DeFi"},
    {"id": "shiba-inu", "symbol": "SHIB", "name": "Shiba Inu", "color": "#FFA409", "coinbase": "SHIB-USD", "kraken": "SHIB/USD", "category": "Meme"},
    {"id": "pepe", "symbol": "PEPE", "name": "Pepe", "color": "#4C9540", "coinbase": "PEPE-USD", "kraken": "PEPE/USD", "category": "Meme"},
    {"id": "bitcoin-cash", "symbol": "BCH", "name": "Bitcoin Cash", "color": "#0AC18E", "coinbase": "BCH-USD", "kraken": "BCH/USD", "category": "Payments"},
    {"id": "stellar", "symbol": "XLM", "name": "Stellar", "color": "#7D8998", "coinbase": "XLM-USD", "kraken": "XLM/USD", "category": "Payments"},
    {"id": "hedera-hashgraph", "symbol": "HBAR", "name": "Hedera", "color": "#8259EF", "coinbase": "HBAR-USD", "kraken": "HBAR/USD", "category": "Layer 1"},
    {"id": "near", "symbol": "NEAR", "name": "NEAR Protocol", "color": "#00EC97", "coinbase": "NEAR-USD", "kraken": "NEAR/USD", "category": "Layer 1"},
    {"id": "cosmos", "symbol": "ATOM", "name": "Cosmos", "color": "#5064FB", "coinbase": "ATOM-USD", "kraken": "ATOM/USD", "category": "Layer 0"},
    {"id": "aptos", "symbol": "APT", "name": "Aptos", "color": "#2ED8A7", "coinbase": "APT-USD", "kraken": "APT/USD", "category": "Layer 1"},
    {"id": "arbitrum", "symbol": "ARB", "name": "Arbitrum", "color": "#28A0F0", "coinbase": "ARB-USD", "kraken": "ARB/USD", "category": "Layer 2"},
    {"id": "optimism", "symbol": "OP", "name": "Optimism", "color": "#FF0420", "coinbase": "OP-USD", "kraken": "OP/USD", "category": "Layer 2"},
    {"id": "polygon-ecosystem-token", "symbol": "POL", "name": "Polygon", "color": "#8247E5", "coinbase": "POL-USD", "kraken": "POL/USD", "category": "Layer 2"},
    {"id": "render-token", "symbol": "RENDER", "name": "Render", "color": "#00D1FF", "coinbase": "RENDER-USD", "kraken": "RENDER/USD", "category": "AI"},
    {"id": "fetch-ai", "symbol": "FET", "name": "ASI Alliance (FET)", "color": "#4F46E5", "coinbase": "FET-USD", "kraken": "FET/USD", "category": "AI"},
    {"id": "bittensor", "symbol": "TAO", "name": "Bittensor", "color": "#A3A3A3", "coinbase": "TAO-USD", "kraken": "TAO/USD", "category": "AI"},
    {"id": "filecoin", "symbol": "FIL", "name": "Filecoin", "color": "#0090FF", "coinbase": "FIL-USD", "kraken": "FIL/USD", "category": "Storage"},
    {"id": "injective-protocol", "symbol": "INJ", "name": "Injective", "color": "#00F2FE", "coinbase": "INJ-USD", "kraken": "INJ/USD", "category": "DeFi"},
    {"id": "internet-computer", "symbol": "ICP", "name": "Internet Computer", "color": "#29ABE2", "coinbase": "ICP-USD", "kraken": "ICP/USD", "category": "Layer 1"},
    {"id": "algorand", "symbol": "ALGO", "name": "Algorand", "color": "#64748B", "coinbase": "ALGO-USD", "kraken": "ALGO/USD", "category": "Layer 1"},
    {"id": "vechain", "symbol": "VET", "name": "VeChain", "color": "#15BDFF", "coinbase": "VET-USD", "kraken": "VET/USD", "category": "Enterprise"},
    {"id": "the-graph", "symbol": "GRT", "name": "The Graph", "color": "#6747ED", "coinbase": "GRT-USD", "kraken": "GRT/USD", "category": "Infra"},
    {"id": "maker", "symbol": "MKR", "name": "Maker", "color": "#1AAB9B", "coinbase": "MKR-USD", "kraken": "MKR/USD", "category": "DeFi"},
    {"id": "lido-dao", "symbol": "LDO", "name": "Lido DAO", "color": "#00A3FF", "coinbase": "LDO-USD", "kraken": "LDO/USD", "category": "Staking"},
    {"id": "bonk", "symbol": "BONK", "name": "Bonk", "color": "#F97316", "coinbase": "BONK-USD", "kraken": "BONK/USD", "category": "Meme"},
    {"id": "dogwifcoin", "symbol": "WIF", "name": "dogwifhat", "color": "#D97706", "coinbase": "WIF-USD", "kraken": "WIF/USD", "category": "Meme"},
    {"id": "ondo-finance", "symbol": "ONDO", "name": "Ondo", "color": "#3B82F6", "coinbase": "ONDO-USD", "kraken": "ONDO/USD", "category": "RWA"},
    {"id": "ethereum-classic", "symbol": "ETC", "name": "Ethereum Classic", "color": "#3AB83A", "coinbase": "ETC-USD", "kraken": "ETC/USD", "category": "Layer 1"},
    {"id": "binancecoin", "symbol": "BNB", "name": "BNB", "color": "#F3BA2F", "coinbase": None, "kraken": None, "category": "Exchange"},
    {"id": "tron", "symbol": "TRX", "name": "TRON", "color": "#FF060A", "coinbase": None, "kraken": "TRX/USD", "category": "Layer 1"},
    {"id": "the-open-network", "symbol": "TON", "name": "Toncoin", "color": "#0098EA", "coinbase": None, "kraken": "TON/USD", "category": "Layer 1"},
    {"id": "monero", "symbol": "XMR", "name": "Monero", "color": "#FF6600", "coinbase": None, "kraken": "XMR/USD", "category": "Privacy"},
    {"id": "tether", "symbol": "USDT", "name": "Tether", "color": "#26A17B", "coinbase": "USDT-USD", "kraken": "USDT/USD", "category": "Stablecoin"},
    {"id": "usd-coin", "symbol": "USDC", "name": "USD Coin", "color": "#2775CA", "coinbase": None, "kraken": "USDC/USD", "category": "Stablecoin"},
]

DEFAULT_WATCHLIST_IDS: List[str] = [
    "bitcoin",
    "ethereum",
    "solana",
    "ripple",
    "dogecoin",
    "chainlink",
]

CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "CAD": "CA$",
    "AUD": "A$",
}

DEFAULT_FX_RATES: Dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 155.0,
    "CAD": 1.38,
    "AUD": 1.53,
}

_PALETTE = [
    "#38BDF8", "#818CF8", "#34D399", "#FBBF24", "#F472B6",
    "#A78BFA", "#2DD4BF", "#FB923C", "#60A5FA", "#4ADE80",
]


def hash_color(text: str) -> str:
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return _PALETTE[h % len(_PALETTE)]


def find_catalog_coin(id_or_symbol: str) -> Optional[Dict[str, Any]]:
    needle = (id_or_symbol or "").strip().lower()
    for item in COIN_CATALOG:
        if item["id"] == needle or item["symbol"].lower() == needle:
            return item
    return None


def format_compact(value: Optional[float]) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    abs_v = abs(value)
    if abs_v >= 1e12:
        return f"{value / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"{value / 1e9:.2f}B"
    if abs_v >= 1e6:
        return f"{value / 1e6:.2f}M"
    if abs_v >= 1e3:
        return f"{value / 1e3:.1f}K"
    return f"{value:.2f}"


def format_money(
    usd_amount: Optional[float],
    currency: str = "USD",
    fx_rates: Optional[Dict[str, float]] = None,
    *,
    compact: bool = False,
    signed: bool = False,
) -> str:
    if usd_amount is None or not math.isfinite(usd_amount):
        return "—"
    rates = fx_rates or DEFAULT_FX_RATES
    rate = rates.get(currency, 1.0)
    val = usd_amount * rate
    abs_v = abs(val)
    sym = CURRENCY_SYMBOLS.get(currency, "$")
    sign = "-" if val < 0 else ("+" if signed and val > 0 else "")

    if compact and abs_v >= 1_000_000:
        return f"{sign}{sym}{format_compact(abs_v)}"

    if currency == "JPY":
        decimals = 4 if abs_v < 1 else 0
    elif abs_v == 0:
        decimals = 2
    elif abs_v < 0.0001:
        decimals = 8
    elif abs_v < 0.01:
        decimals = 6
    elif abs_v < 1:
        decimals = 4
    elif abs_v < 10:
        decimals = 4
    else:
        decimals = 2

    return f"{sign}{sym}{abs_v:,.{decimals}f}"


def format_percent(pct: Optional[float]) -> str:
    if pct is None or not math.isfinite(pct):
        return "—"
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.2f}%"


def format_qty(qty: float) -> str:
    if not qty or not math.isfinite(qty):
        return "0"
    if qty >= 1000:
        return f"{qty:,.2f}"
    if qty >= 1:
        return f"{qty:,.4f}".rstrip("0").rstrip(".")
    return f"{qty:,.6f}".rstrip("0").rstrip(".")
