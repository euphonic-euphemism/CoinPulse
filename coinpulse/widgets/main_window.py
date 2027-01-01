"""Main Qt6 Dashboard Window for CoinPulse."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..catalog import (
    CURRENCY_SYMBOLS,
    format_money,
    format_percent,
    format_qty,
)
from ..defillama import DefiLlamaClient
from ..models import AppStore, CoinItem, PriceAlert
from ..realtime import RealtimeEngine
from ..theme import build_stylesheet, get_palette
from .chart_widget import PriceChartWidget
from .defi_view import DefiLlamaView
from .dialogs import AddCoinDialog, AlertsDialog, HoldingsDialog
from .sparkline import CoinBadge, SparklineWidget


class _PreserveColorDelegate(QStyledItemDelegate):
    """Keeps each cell's explicit ForegroundRole color even when its row is selected."""

    def initStyleOption(self, option, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        if fg is not None:
            color = fg.color() if hasattr(fg, "color") else fg
            option.palette.setColor(option.palette.ColorRole.HighlightedText, color)


class _SortableItem(QTableWidgetItem):
    """QTableWidgetItem supporting numeric sort keys via UserRole."""

    def __lt__(self, other: QTableWidgetItem) -> bool:
        a = self.data(Qt.ItemDataRole.UserRole)
        b = other.data(Qt.ItemDataRole.UserRole)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return super().__lt__(other)


class MainWindow(QMainWindow):
    COL_PIN = 0
    COL_ASSET = 1
    COL_PRICE = 2
    COL_CHANGE = 3
    COL_SPARK = 4
    COL_VOL = 5
    COL_HOLDINGS = 6

    def __init__(
        self,
        store: AppStore,
        engine: RealtimeEngine,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.engine = engine
        self.defi_client = DefiLlamaClient(self)

        self.setWindowTitle("CoinPulse — Real-Time Crypto & DeFi Tracker")
        self.resize(1360, 840)
        self.setMinimumSize(980, 620)
        self._active_page: str = "markets"

        self._selected_coin_id: Optional[str] = (
            self.store.watchlist[0].id if self.store.watchlist else None
        )
        self._chart_range: str = "24h"
        self._row_by_coin: Dict[str, int] = {}
        self._spark_by_coin: Dict[str, SparklineWidget] = {}
        self._badge_by_coin: Dict[str, CoinBadge] = {}
        self._flash_timers: Dict[str, QTimer] = {}
        self._filter_text: str = ""
        self._sort_col: int = -1
        self._sort_order: Qt.SortOrder = Qt.SortOrder.DescendingOrder

        self._mono_font = QFont("JetBrains Mono", 10)
        self._mono_font.setStyleHint(QFont.StyleHint.Monospace)
        self._mono_bold = QFont("JetBrains Mono", 10, QFont.Weight.Bold)
        self._mono_bold.setStyleHint(QFont.StyleHint.Monospace)

        self._build_ui()
        self._connect_signals()
        self._setup_shortcuts()
        self._apply_theme(self.store.prefs.get("theme", "dark"))

        self._rebuild_table()
        self._refresh_summary()
        self._refresh_alerts_badge()
        if self._selected_coin_id:
            self._select_coin(self._selected_coin_id, fetch_history=True)

    # ---------- UI Construction ----------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header Bar
        outer.addWidget(self._build_header())

        # Main Content Area
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, 14, 16, 16)
        body_layout.setSpacing(12)

        # Alert Toast Banner (hidden by default)
        self.toast_banner = QFrame()
        self.toast_banner.setObjectName("ToastBanner")
        self.toast_banner.hide()
        t_lay = QHBoxLayout(self.toast_banner)
        t_lay.setContentsMargins(14, 9, 12, 9)
        self.toast_label = QLabel("")
        self.toast_label.setStyleSheet("font-weight: 600;")
        toast_close = QPushButton("Dismiss")
        toast_close.clicked.connect(self.toast_banner.hide)
        t_lay.addWidget(self.toast_label, 1)
        t_lay.addWidget(toast_close)
        body_layout.addWidget(self.toast_banner)

        # Stacked Pages: 0 = Markets, 1 = DeFiLlama
        self.pages = QStackedWidget()

        markets_page = QWidget()
        markets_lay = QVBoxLayout(markets_page)
        markets_lay.setContentsMargins(0, 0, 0, 0)
        markets_lay.setSpacing(12)
        markets_lay.addLayout(self._build_summary_strip())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_table_panel())
        splitter.addWidget(self._build_detail_panel())
        splitter.setSizes([790, 470])
        markets_lay.addWidget(splitter, 1)

        self.defi_view = DefiLlamaView(self.store, self.defi_client, self)
        self.defi_view.trackTokenRequested.connect(self._on_track_defi_token)

        self.pages.addWidget(markets_page)
        self.pages.addWidget(self.defi_view)
        body_layout.addWidget(self.pages, 1)

        outer.addWidget(body, 1)

    def _build_header(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("HeaderBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 10, 18, 10)
        lay.setSpacing(10)

        # Logo + Brand
        self.logo_badge = CoinBadge("CP", "#3B82F6", size=32)
        title = QLabel("CoinPulse")
        title.setObjectName("AppTitle")
        lay.addWidget(self.logo_badge)
        lay.addWidget(title)

        # Live connection pill
        self.status_pill = QLabel("● Connecting...")
        self.status_pill.setObjectName("StatusPill")
        lay.addWidget(self.status_pill)

        # Segmented workspace switcher: Markets | DeFiLlama
        nav_frame = QFrame()
        nav_frame.setObjectName("NavSegment")
        nav_lay = QHBoxLayout(nav_frame)
        nav_lay.setContentsMargins(3, 3, 3, 3)
        nav_lay.setSpacing(2)
        self._nav_buttons: Dict[str, QPushButton] = {}
        for key, label, tip in (
            ("markets", "Markets", "Live Crypto Watchlist (Ctrl+1)"),
            ("defi", "DeFiLlama", "DeFi TVL, Chains, Stablecoins & Yields (Ctrl+2)"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("NavTab")
            btn.setProperty("active", key == self._active_page)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, k=key: self._set_active_page(k))
            self._nav_buttons[key] = btn
            nav_lay.addWidget(btn)
        lay.addWidget(nav_frame)

        lay.addSpacing(6)

        # Watchlist filter box
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter watchlist (Ctrl+F)...")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.setMaximumWidth(240)
        self.filter_input.textChanged.connect(self._on_filter_changed)
        lay.addWidget(self.filter_input)

        lay.addStretch()

        # Currency selector
        self.currency_combo = QComboBox()
        for code in CURRENCY_SYMBOLS:
            self.currency_combo.addItem(f"{code} ({CURRENCY_SYMBOLS[code]})", code)
        cur_pref = self.store.prefs.get("currency", "USD")
        idx = self.currency_combo.findData(cur_pref)
        if idx >= 0:
            self.currency_combo.setCurrentIndex(idx)
        self.currency_combo.currentIndexChanged.connect(self._on_currency_changed)
        lay.addWidget(self.currency_combo)

        # Alerts button
        self.alerts_btn = QPushButton("Alerts")
        self.alerts_btn.clicked.connect(lambda: self._open_alerts_dialog())
        lay.addWidget(self.alerts_btn)

        # Refresh button
        refresh_btn = QPushButton("Refresh")
        refresh_btn.setToolTip("Refresh market data (F5)")
        refresh_btn.clicked.connect(self._force_refresh)
        lay.addWidget(refresh_btn)

        # Theme toggle
        self.theme_btn = QPushButton("Light Mode")
        self.theme_btn.clicked.connect(self._toggle_theme)
        lay.addWidget(self.theme_btn)

        # Primary Add Coin button
        add_btn = QPushButton("+ Add Coin")
        add_btn.setObjectName("PrimaryButton")
        add_btn.setToolTip("Add any cryptocurrency (Ctrl+K)")
        add_btn.clicked.connect(self._open_add_dialog)
        lay.addWidget(add_btn)

        return bar

    def _build_summary_strip(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        def _make_card(title_text: str) -> tuple[QFrame, QLabel, QLabel]:
            card = QFrame()
            card.setObjectName("SummaryCard")
            v = QVBoxLayout(card)
            v.setContentsMargins(14, 11, 14, 11)
            v.setSpacing(3)
            t = QLabel(title_text)
            t.setObjectName("CardTitle")
            val = QLabel("—")
            val.setObjectName("CardValue")
            val.setFont(QFont("JetBrains Mono", 14, QFont.Weight.Bold))
            sub = QLabel("")
            sub.setObjectName("CardSub")
            v.addWidget(t)
            v.addWidget(val)
            v.addWidget(sub)
            return card, val, sub

        c1, self.sum_port_val, self.sum_port_sub = _make_card("Portfolio Value")
        c2, self.sum_pnl_val, self.sum_pnl_sub = _make_card("Unrealized P&L / Assets")
        c3, self.sum_best_val, self.sum_best_sub = _make_card("Top Gainer (24h)")
        c4, self.sum_worst_val, self.sum_worst_sub = _make_card("Top Loser (24h)")

        for c in (c1, c2, c3, c4):
            c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(c)

        return row

    def _build_table_panel(self) -> QFrame:
        container = QFrame()
        container.setObjectName("TableContainer")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["★", "Asset", "Live Price", "24h Change", "7D Trend", "24h Volume", "Holdings"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(54)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setItemDelegate(_PreserveColorDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        hdr = self.table.horizontalHeader()
        hdr.setHighlightSections(False)
        hdr.setSectionResizeMode(self.COL_PIN, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(self.COL_PIN, 36)
        hdr.setSectionResizeMode(self.COL_ASSET, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(self.COL_PRICE, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(self.COL_CHANGE, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(self.COL_SPARK, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(self.COL_SPARK, 118)
        hdr.setSectionResizeMode(self.COL_VOL, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(self.COL_HOLDINGS, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionsClickable(True)
        hdr.sectionClicked.connect(self._on_header_clicked)

        self.table.cellClicked.connect(self._on_table_cell_clicked)
        self.table.cellDoubleClicked.connect(self._on_table_double_clicked)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)

        lay.addWidget(self.table)
        return container

    def _build_detail_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("DetailPanel")
        panel.setMinimumWidth(370)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        # Coin title row
        top = QHBoxLayout()
        top.setSpacing(10)
        self.detail_badge = CoinBadge("BTC", "#F7931A", size=40)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.detail_name = QLabel("Bitcoin")
        self.detail_name.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.detail_sub = QLabel("BTC · Layer 1")
        self.detail_sub.setObjectName("MutedLabel")
        title_col.addWidget(self.detail_name)
        title_col.addWidget(self.detail_sub)

        self.detail_source_pill = QLabel("Live")
        self.detail_source_pill.setObjectName("StatusPill")

        top.addWidget(self.detail_badge)
        top.addLayout(title_col, 1)
        top.addWidget(self.detail_source_pill, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        # Price + 24h change row
        price_row = QHBoxLayout()
        price_row.setSpacing(10)
        self.detail_price = QLabel("—")
        self.detail_price.setObjectName("DetailPrice")
        self.detail_price.setFont(QFont("JetBrains Mono", 20, QFont.Weight.Bold))
        self.detail_change = QLabel("—")
        self.detail_change.setStyleSheet("font-size: 13px; font-weight: 700; padding: 3px 8px; border-radius: 6px;")
        price_row.addWidget(self.detail_price)
        price_row.addWidget(self.detail_change, 0, Qt.AlignmentFlag.AlignVCenter)
        price_row.addStretch()
        lay.addLayout(price_row)

        # Timeframe buttons
        tf_row = QHBoxLayout()
        tf_row.setSpacing(4)
        self._range_buttons: Dict[str, QPushButton] = {}
        for key, label in (("1h", "1H"), ("24h", "24H"), ("7d", "7D"), ("30d", "30D"), ("1y", "1Y")):
            btn = QPushButton(label)
            btn.setObjectName("RangeButton")
            btn.setProperty("active", key == self._chart_range)
            btn.clicked.connect(lambda _=False, rk=key: self._set_chart_range(rk))
            self._range_buttons[key] = btn
            tf_row.addWidget(btn)
        tf_row.addStretch()
        self.chart_src_lbl = QLabel("")
        self.chart_src_lbl.setObjectName("MutedLabel")
        tf_row.addWidget(self.chart_src_lbl)
        lay.addLayout(tf_row)

        # Interactive QPainter Chart
        self.chart_widget = PriceChartWidget()
        lay.addWidget(self.chart_widget, 1)

        # Stats Grid (2x3)
        grid = QGridLayout()
        grid.setSpacing(8)
        self._stat_labels: Dict[str, QLabel] = {}
        stat_defs = [
            ("high24h", "24h High", 0, 0),
            ("low24h", "24h Low", 0, 1),
            ("vol24h", "24h Volume", 1, 0),
            ("mcap", "Market Cap", 1, 1),
            ("spread", "Bid / Ask", 2, 0),
            ("position", "Your Position", 2, 1),
            ("defi_tvl", "DeFi TVL (DeFiLlama)", 3, 0),
        ]
        for key, title_txt, r, c in stat_defs:
            box = QFrame()
            box.setObjectName("StatBox")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.setSpacing(2)
            t = QLabel(title_txt)
            t.setObjectName("CardTitle")
            v = QLabel("—")
            v.setFont(self._mono_bold)
            bl.addWidget(t)
            bl.addWidget(v)
            self._stat_labels[key] = v
            col_span = 2 if key == "defi_tvl" else 1
            grid.addWidget(box, r, c, 1, col_span)
        lay.addLayout(grid)

        # Action Buttons
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_holdings = QPushButton("Edit Holdings")
        self.btn_holdings.clicked.connect(self._edit_selected_holdings)
        self.btn_alert = QPushButton("Set Alert")
        self.btn_alert.clicked.connect(self._alert_selected_coin)
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setObjectName("DangerButton")
        self.btn_remove.clicked.connect(self._remove_selected_coin)

        actions.addWidget(self.btn_holdings, 1)
        actions.addWidget(self.btn_alert, 1)
        actions.addWidget(self.btn_remove)
        lay.addLayout(actions)

        return panel

    # ---------- Signals & Shortcuts ----------
    def _connect_signals(self) -> None:
        self.store.watchlistChanged.connect(self._on_watchlist_changed)
        self.store.quoteUpdated.connect(self._on_quote_updated)
        self.store.connectionChanged.connect(self._on_connection_changed)
        self.store.alertsChanged.connect(self._refresh_alerts_badge)
        self.store.alertTriggered.connect(self._on_alert_triggered)
        self.store.fxUpdated.connect(self._on_currency_or_fx_updated)
        self.store.prefsChanged.connect(self._on_pref_changed)
        self.engine.historyReady.connect(self._on_history_ready)
        self.defi_client.chainsReady.connect(lambda _: self._refresh_detail_panel())
        self.defi_client.protocolsReady.connect(lambda _: self._refresh_detail_panel())

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+K"), self, self._open_add_dialog)
        QShortcut(QKeySequence("Ctrl+N"), self, self._open_add_dialog)
        QShortcut(QKeySequence("Ctrl+F"), self, self._focus_search)
        QShortcut(QKeySequence("Ctrl+1"), self, lambda: self._set_active_page("markets"))
        QShortcut(QKeySequence("Ctrl+2"), self, lambda: self._set_active_page("defi"))
        QShortcut(QKeySequence("F5"), self, self._force_refresh)

    def _focus_search(self) -> None:
        if self._active_page == "defi":
            self.defi_view.search_input.setFocus()
        else:
            self.filter_input.setFocus()

    def _set_active_page(self, page: str) -> None:
        if page == self._active_page:
            return
        self._active_page = page
        self.pages.setCurrentIndex(1 if page == "defi" else 0)
        self.filter_input.setVisible(page == "markets")
        for k, btn in self._nav_buttons.items():
            btn.setProperty("active", k == page)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if page == "defi":
            self.defi_view.ensure_loaded()

    def _on_track_defi_token(self, token: dict) -> None:
        added = self.store.add_coin(token["id"], token["symbol"], token["name"])
        if added:
            self.toast_label.setText(
                f"✓ Added {token['name']} ({token['symbol']}) from DeFiLlama to your live Markets watchlist."
            )
            self.toast_banner.show()

    # ---------- Theme & Currency ----------
    def _apply_theme(self, theme: str) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(theme))
        self.theme_btn.setText("Light Mode" if theme == "dark" else "Dark Mode")
        self.chart_widget.set_theme(theme)
        is_dark = theme == "dark"
        self.logo_badge.set_dark_theme(is_dark)
        self.detail_badge.set_dark_theme(is_dark)
        for badge in self._badge_by_coin.values():
            badge.set_dark_theme(is_dark)
        pal = get_palette(theme)
        for sp in self._spark_by_coin.values():
            sp.set_colors(pal["green"], pal["red"], pal["text_muted"])
        self.defi_view.apply_theme(theme)
        self._refresh_detail_panel()
        self._refresh_all_rows_styles()

    def _toggle_theme(self) -> None:
        nxt = "light" if self.store.prefs.get("theme", "dark") == "dark" else "dark"
        self.store.set_pref("theme", nxt)

    def _on_pref_changed(self, key: str) -> None:
        if key == "theme":
            self._apply_theme(self.store.prefs["theme"])
        elif key == "currency":
            self._on_currency_or_fx_updated()

    def _on_currency_changed(self) -> None:
        code = self.currency_combo.currentData()
        if code:
            self.store.set_pref("currency", code)

    def _on_currency_or_fx_updated(self) -> None:
        cur = self.store.prefs.get("currency", "USD")
        self.chart_widget.set_currency(cur, self.store.fx_rates)
        for cid in list(self._row_by_coin.keys()):
            self._update_table_row(cid, flash=False)
        self._refresh_summary()
        self._refresh_detail_panel()
        self.defi_view.apply_currency()

    # ---------- Watchlist Table ----------
    def _filtered_sorted_coins(self) -> List[CoinItem]:
        q = self._filter_text.strip().lower()
        coins = [
            c
            for c in self.store.watchlist
            if not q
            or q in c.name.lower()
            or q in c.symbol.lower()
            or q in c.category.lower()
        ]

        def sort_key(c: CoinItem):
            quote = self.store.get_quote(c.id)
            if self._sort_col == self.COL_ASSET:
                val = c.name.lower()
            elif self._sort_col == self.COL_PRICE:
                val = quote.price if quote.price is not None else -1.0
            elif self._sort_col == self.COL_CHANGE:
                val = quote.change_24h if quote.change_24h is not None else -1e9
            elif self._sort_col == self.COL_VOL:
                val = quote.volume_24h if quote.volume_24h is not None else -1.0
            elif self._sort_col == self.COL_HOLDINGS:
                val = (c.holdings * quote.price) if (c.holdings > 0 and quote.price) else -1.0
            else:
                val = c.added_at
            return val

        reverse = self._sort_order == Qt.SortOrder.DescendingOrder
        if self._sort_col >= 0:
            coins.sort(key=sort_key, reverse=reverse)
        else:
            coins.sort(key=lambda c: c.added_at)

        # Pinned coins always stay at top
        pinned = [c for c in coins if c.pinned]
        unpinned = [c for c in coins if not c.pinned]
        return pinned + unpinned

    def _rebuild_table(self) -> None:
        coins = self._filtered_sorted_coins()
        theme = self.store.prefs.get("theme", "dark")
        is_dark = theme == "dark"
        pal = get_palette(theme)

        self.table.clearContents()
        self.table.setRowCount(0)
        self.table.setRowCount(len(coins))
        self._row_by_coin.clear()
        self._spark_by_coin.clear()
        self._badge_by_coin.clear()

        for row, coin in enumerate(coins):
            self._row_by_coin[coin.id] = row

            # Pin cell
            pin_item = QTableWidgetItem("★" if coin.pinned else "☆")
            pin_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            pin_item.setForeground(QColor(pal["amber"] if coin.pinned else pal["text_muted"]))
            pin_item.setData(Qt.ItemDataRole.UserRole, coin.id)
            self.table.setItem(row, self.COL_PIN, pin_item)

            # Asset cell (Badge + Name + Symbol)
            asset_cell = QWidget()
            asset_cell.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            al = QHBoxLayout(asset_cell)
            al.setContentsMargins(6, 4, 6, 4)
            al.setSpacing(10)
            badge = CoinBadge(coin.symbol, coin.color, size=32)
            badge.set_dark_theme(is_dark)
            self._badge_by_coin[coin.id] = badge
            text_col = QVBoxLayout()
            text_col.setSpacing(0)
            name_lbl = QLabel(coin.name)
            name_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
            sym_lbl = QLabel(f"{coin.symbol}  ·  {coin.category}")
            sym_lbl.setObjectName("MutedLabel")
            text_col.addWidget(name_lbl)
            text_col.addWidget(sym_lbl)
            al.addWidget(badge)
            al.addLayout(text_col, 1)
            self.table.setCellWidget(row, self.COL_ASSET, asset_cell)

            asset_item = QTableWidgetItem("")
            asset_item.setData(Qt.ItemDataRole.UserRole, coin.id)
            self.table.setItem(row, self.COL_ASSET, asset_item)

            # Price cell
            price_item = _SortableItem("—")
            price_item.setFont(self._mono_bold)
            price_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, self.COL_PRICE, price_item)

            # 24h change cell
            chg_item = _SortableItem("—")
            chg_item.setFont(self._mono_bold)
            chg_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, self.COL_CHANGE, chg_item)

            # 7D sparkline widget
            spark = SparklineWidget()
            spark.set_colors(pal["green"], pal["red"], pal["text_muted"])
            self._spark_by_coin[coin.id] = spark
            self.table.setCellWidget(row, self.COL_SPARK, spark)

            # Volume cell
            vol_item = _SortableItem("—")
            vol_item.setFont(self._mono_font)
            vol_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            vol_item.setForeground(QColor(pal["text_secondary"]))
            self.table.setItem(row, self.COL_VOL, vol_item)

            # Holdings cell
            hold_item = _SortableItem("—")
            hold_item.setFont(self._mono_font)
            hold_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, self.COL_HOLDINGS, hold_item)

            self._update_table_row(coin.id, flash=False)

        if self._selected_coin_id in self._row_by_coin:
            self.table.selectRow(self._row_by_coin[self._selected_coin_id])

    def _refresh_all_rows_styles(self) -> None:
        for cid in list(self._row_by_coin.keys()):
            self._update_table_row(cid, flash=False)

    def _update_table_row(self, coin_id: str, *, flash: bool = False) -> None:
        row = self._row_by_coin.get(coin_id)
        if row is None or row >= self.table.rowCount():
            return
        coin = self.store.get_coin(coin_id)
        if not coin:
            return

        q = self.store.get_quote(coin_id)
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        # Price
        price_item = self.table.item(row, self.COL_PRICE)
        if price_item:
            price_item.setText(format_money(q.price, cur, self.store.fx_rates))
            price_item.setData(Qt.ItemDataRole.UserRole, q.price or 0.0)
            if flash and q.last_tick_dir in ("up", "down"):
                self._flash_price_cell(coin_id, price_item, q.last_tick_dir)
            else:
                price_item.setForeground(QColor(pal["text"]))

        # 24h change
        chg_item = self.table.item(row, self.COL_CHANGE)
        if chg_item:
            chg_item.setText(format_percent(q.change_24h))
            chg_item.setData(Qt.ItemDataRole.UserRole, q.change_24h or 0.0)
            if q.change_24h is None:
                chg_item.setForeground(QColor(pal["text_muted"]))
            elif q.change_24h >= 0:
                chg_item.setForeground(QColor(pal["green"]))
            else:
                chg_item.setForeground(QColor(pal["red"]))

        # Sparkline
        spark = self._spark_by_coin.get(coin_id)
        if spark:
            is_pos = (
                (q.change_24h >= 0)
                if q.change_24h is not None
                else (len(q.sparkline) >= 2 and q.sparkline[-1] >= q.sparkline[0])
            )
            spark.set_data(q.sparkline, is_pos)

        # Volume
        vol_item = self.table.item(row, self.COL_VOL)
        if vol_item:
            vol_item.setText(
                format_money(q.volume_24h, cur, self.store.fx_rates, compact=True)
            )
            vol_item.setForeground(QColor(pal["text_secondary"]))

        # Holdings
        hold_item = self.table.item(row, self.COL_HOLDINGS)
        if hold_item:
            if coin.holdings > 0:
                val = (coin.holdings * q.price) if q.price is not None else None
                val_str = format_money(val, cur, self.store.fx_rates) if val is not None else "—"
                hold_item.setText(f"{val_str}\n{format_qty(coin.holdings)} {coin.symbol}")
                hold_item.setForeground(QColor(pal["text"]))
            else:
                hold_item.setText("Add")
                hold_item.setForeground(QColor(pal["text_muted"]))

    def _flash_price_cell(self, coin_id: str, item: QTableWidgetItem, direction: str) -> None:
        pal = get_palette(self.store.prefs.get("theme", "dark"))
        flash_color = QColor(pal["green"] if direction == "up" else pal["red"])
        bg_color = QColor(flash_color)
        bg_color.setAlpha(36)
        item.setForeground(flash_color)
        item.setBackground(bg_color)

        old_timer = self._flash_timers.get(coin_id)
        if old_timer:
            old_timer.stop()

        timer = QTimer(self)
        timer.setSingleShot(True)

        def _reset() -> None:
            row = self._row_by_coin.get(coin_id)
            if row is not None and row < self.table.rowCount():
                cell = self.table.item(row, self.COL_PRICE)
                if cell:
                    cur_pal = get_palette(self.store.prefs.get("theme", "dark"))
                    cell.setForeground(QColor(cur_pal["text"]))
                    cell.setBackground(QColor(0, 0, 0, 0))

        timer.timeout.connect(_reset)
        self._flash_timers[coin_id] = timer
        timer.start(550)

    # ---------- Summary Strip ----------
    def _refresh_summary(self) -> None:
        s = self.store.portfolio_summary()
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        if s["holdings_count"] > 0:
            self.sum_port_val.setText(format_money(s["total_value"], cur, self.store.fx_rates))
            d_usd = format_money(s["change_24h_usd"], cur, self.store.fx_rates, signed=True)
            d_pct = format_percent(s["change_24h_pct"])
            color = pal["green"] if s["change_24h_usd"] >= 0 else pal["red"]
            self.sum_port_sub.setText(f"24h: {d_usd} ({d_pct})")
            self.sum_port_sub.setStyleSheet(f"color: {color}; font-weight: 600;")
        else:
            self.sum_port_val.setText(format_money(0.0, cur, self.store.fx_rates))
            self.sum_port_sub.setText("Click 'Add' in Holdings to track portfolio")
            self.sum_port_sub.setStyleSheet(f"color: {pal['text_secondary']};")

        if s["pnl_usd"] is not None:
            self.sum_pnl_val.setText(
                format_money(s["pnl_usd"], cur, self.store.fx_rates, signed=True)
            )
            color = pal["green"] if s["pnl_usd"] >= 0 else pal["red"]
            self.sum_pnl_val.setStyleSheet(f"color: {color};")
            self.sum_pnl_sub.setText(
                f"{format_percent(s['pnl_pct'])} across {s['holdings_count']} holding(s)"
            )
        else:
            self.sum_pnl_val.setText(f"{len(self.store.watchlist)} Coins")
            self.sum_pnl_val.setStyleSheet("")
            self.sum_pnl_sub.setText("Live watchlist active")

        if s["best"]:
            coin, pct = s["best"]
            self.sum_best_val.setText(f"{coin.symbol}  {format_percent(pct)}")
            self.sum_best_val.setStyleSheet(f"color: {pal['green']};")
            self.sum_best_sub.setText(coin.name)
        else:
            self.sum_best_val.setText("—")
            self.sum_best_val.setStyleSheet("")
            self.sum_best_sub.setText("Waiting for data")

        if s["worst"]:
            coin, pct = s["worst"]
            self.sum_worst_val.setText(f"{coin.symbol}  {format_percent(pct)}")
            color = pal["red"] if pct < 0 else pal["green"]
            self.sum_worst_val.setStyleSheet(f"color: {color};")
            self.sum_worst_sub.setText(coin.name)
        else:
            self.sum_worst_val.setText("—")
            self.sum_worst_val.setStyleSheet("")
            self.sum_worst_sub.setText("Waiting for data")

    # ---------- Right Detail & Chart Panel ----------
    def _select_coin(self, coin_id: str, *, fetch_history: bool = True) -> None:
        coin = self.store.get_coin(coin_id)
        if not coin:
            return
        self._selected_coin_id = coin_id
        if coin_id in self._row_by_coin:
            self.table.selectRow(self._row_by_coin[coin_id])
        self._refresh_detail_panel()
        if fetch_history:
            self.chart_widget.set_loading(True)
            self.chart_src_lbl.setText("Loading...")
            self.engine.fetch_history(coin, self._chart_range)

    def _set_chart_range(self, range_key: str) -> None:
        if range_key == self._chart_range:
            return
        self._chart_range = range_key
        for k, btn in self._range_buttons.items():
            btn.setProperty("active", k == range_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if self._selected_coin_id:
            coin = self.store.get_coin(self._selected_coin_id)
            if coin:
                self.chart_widget.set_loading(True)
                self.chart_src_lbl.setText("Loading...")
                self.engine.fetch_history(coin, self._chart_range)

    def _on_history_ready(
        self, coin_id: str, range_key: str, points: list, source: str
    ) -> None:
        if coin_id != self._selected_coin_id or range_key != self._chart_range:
            return
        cur = self.store.prefs.get("currency", "USD")
        self.chart_widget.set_currency(cur, self.store.fx_rates)
        if points:
            self.chart_widget.set_data(points, range_key)
            self.chart_src_lbl.setText(f"Chart · {source}")
        else:
            # Fallback to 7d sparkline if available
            q = self.store.get_quote(coin_id)
            if q.sparkline and len(q.sparkline) >= 2:
                now_ms = (q.updated_at or 0) * 1000.0
                step = (7 * 86400 * 1000.0) / len(q.sparkline)
                pts = [
                    {"t": now_ms - (len(q.sparkline) - 1 - i) * step, "price": v}
                    for i, v in enumerate(q.sparkline)
                ]
                self.chart_widget.set_data(pts, "7d")
                self.chart_src_lbl.setText("7D Trend")
            else:
                self.chart_widget.set_data([], range_key)
                self.chart_src_lbl.setText("Chart unavailable")

    def _refresh_detail_panel(self) -> None:
        if not self._selected_coin_id:
            return
        coin = self.store.get_coin(self._selected_coin_id)
        if not coin:
            return
        q = self.store.get_quote(coin.id)
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        self.detail_badge.set_coin(coin.symbol, coin.color)
        self.detail_name.setText(coin.name)
        rank_txt = f"  ·  Rank #{q.rank}" if q.rank else ""
        self.detail_sub.setText(f"{coin.symbol}  ·  {coin.category}{rank_txt}")

        src = q.source or "Syncing"
        is_ws = "WS" in src
        self.detail_source_pill.setText(f"⚡ {src}" if is_ws else src)
        self.detail_source_pill.setStyleSheet(
            f"color: {pal['green'] if is_ws else pal['text_secondary']};"
        )

        self.detail_price.setText(format_money(q.price, cur, self.store.fx_rates))

        if q.change_24h is not None and math.isfinite(q.change_24h):
            is_up = q.change_24h >= 0
            fg = pal["green"] if is_up else pal["red"]
            bg = pal["green_bg"] if is_up else pal["red_bg"]
            self.detail_change.setText(f"{'▲' if is_up else '▼'} {format_percent(q.change_24h)} (24h)")
            self.detail_change.setStyleSheet(
                f"color: {fg}; background-color: {bg}; font-size: 12px; font-weight: 700; "
                "padding: 3px 8px; border-radius: 6px;"
            )
        else:
            self.detail_change.setText("—")
            self.detail_change.setStyleSheet(f"color: {pal['text_muted']};")

        self._stat_labels["high24h"].setText(format_money(q.high_24h, cur, self.store.fx_rates))
        self._stat_labels["low24h"].setText(format_money(q.low_24h, cur, self.store.fx_rates))
        self._stat_labels["vol24h"].setText(
            format_money(q.volume_24h, cur, self.store.fx_rates, compact=True)
        )
        self._stat_labels["mcap"].setText(
            format_money(q.market_cap, cur, self.store.fx_rates, compact=True)
        )

        if q.best_bid and q.best_ask:
            bid_s = format_money(q.best_bid, cur, self.store.fx_rates)
            ask_s = format_money(q.best_ask, cur, self.store.fx_rates)
            self._stat_labels["spread"].setText(f"{bid_s} / {ask_s}")
        else:
            self._stat_labels["spread"].setText("—")

        if coin.holdings > 0 and q.price is not None:
            val = coin.holdings * q.price
            pos_txt = f"{format_money(val, cur, self.store.fx_rates)}"
            if coin.avg_cost > 0:
                pnl = val - (coin.holdings * coin.avg_cost)
                pos_txt += f" ({format_money(pnl, cur, self.store.fx_rates, signed=True)})"
            self._stat_labels["position"].setText(pos_txt)
        else:
            self._stat_labels["position"].setText("No holdings")

        tvl_match = self.defi_client.tvl_by_gecko_id.get(coin.id)
        if tvl_match:
            lbl, tvl_val = tvl_match
            self._stat_labels["defi_tvl"].setText(
                f"{format_money(tvl_val, cur, self.store.fx_rates, compact=True)}  ({lbl})"
            )
        else:
            self._stat_labels["defi_tvl"].setText("N/A (open DeFiLlama tab to sync)")

    # ---------- Event Handlers ----------
    def _on_watchlist_changed(self, action: str, coin_id: str) -> None:
        if action == "add":
            self._selected_coin_id = coin_id
        elif action == "remove" and self._selected_coin_id == coin_id:
            self._selected_coin_id = (
                self.store.watchlist[0].id if self.store.watchlist else None
            )
        self._rebuild_table()
        self._refresh_summary()
        if self._selected_coin_id:
            self._select_coin(self._selected_coin_id, fetch_history=(action in ("add", "remove")))

    def _on_quote_updated(self, coin_id: str, is_live_tick: bool) -> None:
        self._update_table_row(coin_id, flash=is_live_tick)
        self._refresh_summary()
        if coin_id == self._selected_coin_id:
            self._refresh_detail_panel()
            if is_live_tick:
                q = self.store.get_quote(coin_id)
                if q.price is not None:
                    self.chart_widget.append_live_tick(q.price)

    def _on_connection_changed(self, status: str, label: str, _tps: int) -> None:
        pal = get_palette(self.store.prefs.get("theme", "dark"))
        dot_color = (
            pal["green"]
            if status == "live"
            else (pal["amber"] if status == "polling" else pal["text_muted"])
        )
        self.status_pill.setText(f"● {label}")
        self.status_pill.setStyleSheet(f"color: {dot_color};")

    def _on_filter_changed(self, text: str) -> None:
        self._filter_text = text
        self._rebuild_table()

    def _on_header_clicked(self, col: int) -> None:
        if col in (self.COL_PIN, self.COL_SPARK):
            return
        if self._sort_col == col:
            self._sort_order = (
                Qt.SortOrder.AscendingOrder
                if self._sort_order == Qt.SortOrder.DescendingOrder
                else Qt.SortOrder.DescendingOrder
            )
        else:
            self._sort_col = col
            self._sort_order = (
                Qt.SortOrder.AscendingOrder
                if col == self.COL_ASSET
                else Qt.SortOrder.DescendingOrder
            )
        self._rebuild_table()

    def _coin_id_for_row(self, row: int) -> Optional[str]:
        item = self.table.item(row, self.COL_PIN)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_table_cell_clicked(self, row: int, col: int) -> None:
        cid = self._coin_id_for_row(row)
        if not cid:
            return
        if col == self.COL_PIN:
            self.store.toggle_pin(cid)
            return
        if col == self.COL_HOLDINGS:
            coin = self.store.get_coin(cid)
            if coin:
                HoldingsDialog(self.store, coin, self).exec()
            return
        if cid != self._selected_coin_id:
            self._select_coin(cid, fetch_history=True)

    def _on_table_double_clicked(self, row: int, _col: int) -> None:
        cid = self._coin_id_for_row(row)
        if cid:
            coin = self.store.get_coin(cid)
            if coin:
                HoldingsDialog(self.store, coin, self).exec()

    def _on_table_context_menu(self, pos: QPoint) -> None:
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
        cid = self._coin_id_for_row(row)
        if not cid:
            return
        coin = self.store.get_coin(cid)
        if not coin:
            return

        menu = QMenu(self)
        act_pin = QAction("Unpin" if coin.pinned else "Pin to Top", self)
        act_pin.triggered.connect(lambda: self.store.toggle_pin(cid))

        act_hold = QAction("Edit Holdings...", self)
        act_hold.triggered.connect(lambda: HoldingsDialog(self.store, coin, self).exec())

        act_alert = QAction("Set Price Alert...", self)
        act_alert.triggered.connect(lambda: self._open_alerts_dialog(cid))

        act_remove = QAction(f"Remove {coin.symbol}", self)
        act_remove.triggered.connect(lambda: self.store.remove_coin(cid))

        menu.addAction(act_pin)
        menu.addAction(act_hold)
        menu.addAction(act_alert)
        menu.addSeparator()
        menu.addAction(act_remove)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ---------- Dialogs & Actions ----------
    def _open_add_dialog(self) -> None:
        dlg = AddCoinDialog(self.store, self.engine, self)
        dlg.exec()

    def _open_alerts_dialog(self, coin_id: Optional[str] = None) -> None:
        dlg = AlertsDialog(self.store, default_coin_id=coin_id or self._selected_coin_id, parent=self)
        dlg.exec()

    def _edit_selected_holdings(self) -> None:
        if not self._selected_coin_id:
            return
        coin = self.store.get_coin(self._selected_coin_id)
        if coin:
            HoldingsDialog(self.store, coin, self).exec()

    def _alert_selected_coin(self) -> None:
        self._open_alerts_dialog(self._selected_coin_id)

    def _remove_selected_coin(self) -> None:
        if not self._selected_coin_id:
            return
        coin = self.store.get_coin(self._selected_coin_id)
        if not coin:
            return
        ans = QMessageBox.question(
            self,
            "Remove Coin",
            f"Remove {coin.name} ({coin.symbol}) from your watchlist?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.store.remove_coin(coin.id)

    def _force_refresh(self) -> None:
        if self._active_page == "defi":
            self.defi_view.refresh(force=True)
            return
        self.engine.fetch_fast_tickers()
        self.engine.fetch_markets()
        if self._selected_coin_id:
            coin = self.store.get_coin(self._selected_coin_id)
            if coin:
                self.engine.fetch_history(coin, self._chart_range)

    def _refresh_alerts_badge(self) -> None:
        active = sum(1 for a in self.store.alerts if not a.triggered)
        self.alerts_btn.setText(f"Alerts ({active})" if active > 0 else "Alerts")

    def _on_alert_triggered(self, alert: PriceAlert) -> None:
        op = "above" if alert.condition == "above" else "below"
        target_s = format_money(alert.target_price, "USD")
        hit_s = format_money(alert.triggered_price, "USD")
        self.toast_label.setText(
            f"🔔 Price Alert Triggered: {alert.symbol} moved {op} {target_s} (now {hit_s})"
        )
        self.toast_banner.show()
        QApplication.beep()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.engine.stop()
        super().closeEvent(event)
