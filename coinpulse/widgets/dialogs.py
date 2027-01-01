"""Modal dialogs: Add Coin (instant + live search), Edit Holdings, and Price Alerts."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..catalog import COIN_CATALOG, find_catalog_coin, format_money
from ..models import AppStore, CoinItem
from ..realtime import RealtimeEngine


class AddCoinDialog(QDialog):
    """Search curated coins or query CoinGecko live to add any coin + optional holdings."""

    def __init__(
        self,
        store: AppStore,
        engine: RealtimeEngine,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.engine = engine
        self.setWindowTitle("Add Cryptocurrency")
        self.resize(500, 560)

        self._selected: Optional[Dict[str, Any]] = None
        self._remote_results: List[Dict[str, Any]] = []
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._trigger_remote_search)

        self.engine.searchResultsReady.connect(self._on_remote_results)
        self._build_ui()
        self._populate_list("")

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QLabel("Track a New Coin")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        root.addWidget(title)

        sub = QLabel(
            "Pick from popular coins or search any cryptocurrency by name or ticker symbol."
        )
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        root.addWidget(sub)

        # Quick-add popular chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        quick_ids = ["cardano", "avalanche-2", "sui", "polkadot", "litecoin", "pepe", "aave", "render-token"]
        for cid in quick_ids:
            if self.store.has_coin(cid):
                continue
            cat = find_catalog_coin(cid)
            if not cat:
                continue
            btn = QPushButton(f"+ {cat['symbol']}")
            btn.setObjectName("ChipButton")
            btn.clicked.connect(lambda _=False, c=cat: self._quick_add(c))
            chips_row.addWidget(btn)
        chips_row.addStretch()
        if chips_row.count() > 1:
            root.addLayout(chips_row)

        # Search input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search coin name or ticker (e.g. BTC, Solana, Kaspa, Sui)...")
        self.search_input.textChanged.connect(self._on_search_changed)
        root.addWidget(self.search_input)

        self.status_lbl = QLabel("Popular coins (45 curated + live CoinGecko search)")
        self.status_lbl.setObjectName("MutedLabel")
        root.addWidget(self.status_lbl)

        # Results list
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(lambda _: self._confirm_add())
        root.addWidget(self.list_widget, 1)

        # Optional holdings box
        holdings_frame = QFrame()
        holdings_frame.setObjectName("StatBox")
        h_layout = QHBoxLayout(holdings_frame)
        h_layout.setContentsMargins(12, 10, 12, 10)
        h_layout.setSpacing(12)

        qty_col = QVBoxLayout()
        qty_lbl = QLabel("Holdings Qty (optional)")
        qty_lbl.setObjectName("MutedLabel")
        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.0, 1e12)
        self.qty_spin.setDecimals(6)
        self.qty_spin.setValue(0.0)
        qty_col.addWidget(qty_lbl)
        qty_col.addWidget(self.qty_spin)

        cost_col = QVBoxLayout()
        cost_lbl = QLabel("Avg Buy Price in USD (optional)")
        cost_lbl.setObjectName("MutedLabel")
        self.cost_spin = QDoubleSpinBox()
        self.cost_spin.setRange(0.0, 1e9)
        self.cost_spin.setDecimals(4)
        self.cost_spin.setPrefix("$ ")
        self.cost_spin.setValue(0.0)
        cost_col.addWidget(cost_lbl)
        cost_col.addWidget(self.cost_spin)

        h_layout.addLayout(qty_col)
        h_layout.addLayout(cost_col)
        root.addWidget(holdings_frame)

        # Footer buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        self.add_btn = QPushButton("Add to Watchlist")
        self.add_btn.setObjectName("PrimaryButton")
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self._confirm_add)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.add_btn)
        root.addLayout(btn_row)

        self.search_input.setFocus()

    def _quick_add(self, cat: Dict[str, Any]) -> None:
        self.store.add_coin(
            cat["id"],
            cat["symbol"],
            cat["name"],
            color=cat.get("color"),
            coinbase=cat.get("coinbase"),
            kraken=cat.get("kraken"),
            category=cat.get("category", "Crypto"),
        )
        self.accept()

    def _on_search_changed(self, text: str) -> None:
        q = text.strip()
        self._populate_list(q)
        if len(q) >= 2:
            self.status_lbl.setText(f"Searching CoinGecko for '{q}'...")
            self._search_timer.start(350)
        else:
            self._search_timer.stop()
            self._remote_results = []
            self.status_lbl.setText("Popular coins (45 curated + live CoinGecko search)")

    def _trigger_remote_search(self) -> None:
        q = self.search_input.text().strip()
        if len(q) >= 2:
            self.engine.search_coins(q)

    def _on_remote_results(self, query: str, results: List[Dict[str, Any]]) -> None:
        if query.strip().lower() != self.search_input.text().strip().lower():
            return
        self._remote_results = results
        self._populate_list(query)
        self.status_lbl.setText(
            f"Showing {self.list_widget.count()} match(es) for '{query}'"
        )

    def _populate_list(self, query: str) -> None:
        q = query.strip().lower()
        self.list_widget.clear()
        seen = set()

        # Local catalog first
        for c in COIN_CATALOG:
            if q and q not in c["name"].lower() and q not in c["symbol"].lower() and q not in c["category"].lower():
                continue
            seen.add(c["id"])
            self._append_coin_row(c, is_live_ws=bool(c.get("coinbase") or c.get("kraken")))

        # Remote CoinGecko results
        if q:
            for r in self._remote_results:
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                self._append_coin_row(r, is_live_ws=False)

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        else:
            self._selected = None
            self.add_btn.setEnabled(False)

    def _append_coin_row(self, coin: Dict[str, Any], is_live_ws: bool) -> None:
        already = self.store.has_coin(coin["id"])
        tag = "Tracked" if already else (coin.get("category") or (f"Rank #{coin['rank']}" if coin.get("rank") else "CoinGecko"))
        ws_badge = "  ·  ⚡ Live WS" if is_live_ws else ""
        text = f"{coin['symbol']}  —  {coin['name']}   [{tag}]{ws_badge}"
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, coin)
        if already:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        self.list_widget.addItem(item)

    def _on_selection_changed(self, current: Optional[QListWidgetItem], _prev) -> None:
        if current is None or not (current.flags() & Qt.ItemFlag.ItemIsEnabled):
            self._selected = None
            self.add_btn.setEnabled(False)
            return
        self._selected = current.data(Qt.ItemDataRole.UserRole)
        self.add_btn.setEnabled(self._selected is not None)
        if self._selected:
            self.add_btn.setText(f"Add {self._selected['symbol']} to Watchlist")

    def _confirm_add(self) -> None:
        if not self._selected:
            return
        c = self._selected
        self.store.add_coin(
            c["id"],
            c["symbol"],
            c["name"],
            color=c.get("color"),
            coinbase=c.get("coinbase", "__auto__"),
            kraken=c.get("kraken", "__auto__"),
            category=c.get("category", "Crypto"),
            holdings=self.qty_spin.value(),
            avg_cost=self.cost_spin.value(),
        )
        self.accept()


class HoldingsDialog(QDialog):
    """Edit portfolio quantity & average buy price for a tracked coin."""

    def __init__(
        self,
        store: AppStore,
        coin: CoinItem,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.coin = coin
        self.setWindowTitle(f"Holdings — {coin.name} ({coin.symbol})")
        self.resize(380, 210)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        quote = store.get_quote(coin.id)
        price_str = (
            format_money(quote.price, "USD") if quote.price is not None else "—"
        )
        header = QLabel(f"{coin.name} ({coin.symbol})  ·  Current Price: {price_str}")
        header.setStyleSheet("font-size: 14px; font-weight: 700;")
        root.addWidget(header)

        form = QFormLayout()
        form.setSpacing(10)

        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.0, 1e12)
        self.qty_spin.setDecimals(6)
        self.qty_spin.setValue(coin.holdings)
        form.addRow(f"Quantity ({coin.symbol}):", self.qty_spin)

        self.cost_spin = QDoubleSpinBox()
        self.cost_spin.setRange(0.0, 1e9)
        self.cost_spin.setDecimals(4)
        self.cost_spin.setPrefix("$ ")
        self.cost_spin.setValue(coin.avg_cost)
        form.addRow("Avg Buy Price (USD):", self.cost_spin)

        root.addLayout(form)
        root.addStretch()

        btns = QHBoxLayout()
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("DangerButton")
        clear_btn.clicked.connect(self._clear)
        btns.addWidget(clear_btn)
        btns.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Holdings")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        root.addLayout(btns)

    def _clear(self) -> None:
        self.qty_spin.setValue(0.0)
        self.cost_spin.setValue(0.0)

    def _save(self) -> None:
        self.store.update_holdings(
            self.coin.id, self.qty_spin.value(), self.cost_spin.value()
        )
        self.accept()


class AlertsDialog(QDialog):
    """Create and manage real-time price alerts."""

    def __init__(
        self,
        store: AppStore,
        default_coin_id: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Price Alerts")
        self.resize(480, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QLabel("Real-Time Price Alerts")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        root.addWidget(title)

        # Creation row
        form_box = QFrame()
        form_box.setObjectName("StatBox")
        f_lay = QHBoxLayout(form_box)
        f_lay.setContentsMargins(10, 10, 10, 10)
        f_lay.setSpacing(8)

        self.coin_combo = QComboBox()
        for idx, c in enumerate(self.store.watchlist):
            self.coin_combo.addItem(f"{c.symbol} — {c.name}", c.id)
            if default_coin_id and c.id == default_coin_id:
                self.coin_combo.setCurrentIndex(idx)
        self.coin_combo.currentIndexChanged.connect(self._prefill_price)

        self.cond_combo = QComboBox()
        self.cond_combo.addItem("Above ≥", "above")
        self.cond_combo.addItem("Below ≤", "below")

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.00000001, 1e9)
        self.price_spin.setDecimals(6)
        self.price_spin.setPrefix("$ ")
        self.price_spin.setMinimumWidth(130)

        create_btn = QPushButton("Add Alert")
        create_btn.setObjectName("PrimaryButton")
        create_btn.clicked.connect(self._create_alert)

        f_lay.addWidget(self.coin_combo, 2)
        f_lay.addWidget(self.cond_combo, 1)
        f_lay.addWidget(self.price_spin, 2)
        f_lay.addWidget(create_btn)
        root.addWidget(form_box)

        self.list_widget = QListWidget()
        root.addWidget(self.list_widget, 1)

        footer = QHBoxLayout()
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._delete_selected)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(del_btn)
        footer.addStretch()
        footer.addWidget(close_btn)
        root.addLayout(footer)

        self._prefill_price()
        self._refresh_list()

    def _prefill_price(self) -> None:
        cid = self.coin_combo.currentData()
        if not cid:
            return
        q = self.store.get_quote(cid)
        if q.price:
            self.price_spin.setValue(q.price)

    def _create_alert(self) -> None:
        cid = self.coin_combo.currentData()
        if not cid:
            return
        coin = self.store.get_coin(cid)
        if not coin:
            return
        cond = self.cond_combo.currentData()
        target = self.price_spin.value()
        if target <= 0:
            return
        self.store.add_alert(coin.id, coin.symbol, cond, target)
        self._refresh_list()

    def _delete_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        alert_id = item.data(Qt.ItemDataRole.UserRole)
        if alert_id:
            self.store.remove_alert(alert_id)
            self._refresh_list()

    def _refresh_list(self) -> None:
        self.list_widget.clear()
        if not self.store.alerts:
            placeholder = QListWidgetItem("No price alerts set yet. Add one above!")
            placeholder.setFlags(placeholder.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.list_widget.addItem(placeholder)
            return
        for a in self.store.alerts:
            status = "✓ TRIGGERED" if a.triggered else "● Active"
            op = "≥" if a.condition == "above" else "≤"
            price_txt = format_money(a.target_price, "USD")
            item = QListWidgetItem(f"{status}   |   {a.symbol} {op} {price_txt}")
            item.setData(Qt.ItemDataRole.UserRole, a.id)
            self.list_widget.addItem(item)
