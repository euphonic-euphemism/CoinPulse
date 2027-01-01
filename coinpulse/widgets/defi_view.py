"""DeFiLlama Dashboard Widget: Protocols TVL, Chains, Stablecoins, and Top Yields."""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..catalog import find_catalog_coin, format_money, format_percent, hash_color
from ..defillama import DefiLlamaClient
from ..models import AppStore
from ..theme import get_palette
from .chart_widget import PriceChartWidget
from .sparkline import CoinBadge


class _PreserveColorDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        if fg is not None:
            color = fg.color() if hasattr(fg, "color") else fg
            option.palette.setColor(option.palette.ColorRole.HighlightedText, color)


class _NumericItem(QTableWidgetItem):
    def __lt__(self, other: QTableWidgetItem) -> bool:
        a = self.data(Qt.ItemDataRole.UserRole)
        b = other.data(Qt.ItemDataRole.UserRole)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return super().__lt__(other)


class DefiLlamaView(QWidget):
    """Native Qt6 DeFiLlama explorer embedded inside CoinPulse."""

    trackTokenRequested = pyqtSignal(dict)  # {id, symbol, name}

    def __init__(
        self,
        store: AppStore,
        client: DefiLlamaClient,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.client = client

        self._active_tab: str = "protocols"  # protocols | chains | stablecoins | yields
        self._loaded: bool = False
        self._yields_loaded: bool = False
        self._protocols: List[Dict[str, Any]] = []
        self._chains: List[Dict[str, Any]] = []
        self._stablecoins: List[Dict[str, Any]] = []
        self._yields: List[Dict[str, Any]] = []
        self._visible_rows: List[Dict[str, Any]] = []

        self._chart_range: str = "1y"  # 30d | 90d | 1y | all
        self._active_hist_key: str = "global"
        self._raw_hist_points: List[Dict[str, float]] = []
        self._selected_trackable: Optional[Dict[str, str]] = None

        self._mono_font = QFont("JetBrains Mono", 10)
        self._mono_font.setStyleHint(QFont.StyleHint.Monospace)
        self._mono_bold = QFont("JetBrains Mono", 10, QFont.Weight.Bold)
        self._mono_bold.setStyleHint(QFont.StyleHint.Monospace)

        self._build_ui()
        self._connect_signals()

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        self.refresh(force=False)

    def refresh(self, *, force: bool = True) -> None:
        self.status_lbl.setText("Syncing DeFiLlama...")
        self.client.fetch_protocols(force=force)
        self.client.fetch_chains(force=force)
        self.client.fetch_stablecoins(force=force)
        self.client.fetch_global_tvl_history(force=force)
        if self._active_tab == "yields" or self._yields_loaded:
            self._yields_loaded = True
            self.client.fetch_yields(force=force)

    def apply_theme(self, theme: str) -> None:
        is_dark = theme == "dark"
        self.detail_badge.set_dark_theme(is_dark)
        self.chart_widget.set_theme(theme)
        self._refresh_summary()
        self._render_table()

    def apply_currency(self) -> None:
        cur = self.store.prefs.get("currency", "USD")
        self.chart_widget.set_currency(cur, self.store.fx_rates)
        self._refresh_summary()
        self._render_table()
        self._apply_chart_range()

    # ---------- UI Layout ----------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # KPI Summary Strip
        root.addLayout(self._build_summary_strip())

        # Sub-navigation & filter bar
        bar = QHBoxLayout()
        bar.setSpacing(8)

        self._subtab_buttons: Dict[str, QPushButton] = {}
        for key, label in (
            ("protocols", "Protocols"),
            ("chains", "Chains"),
            ("stablecoins", "Stablecoins"),
            ("yields", "Top Yields"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("RangeButton")
            btn.setProperty("active", key == self._active_tab)
            btn.clicked.connect(lambda _=False, k=key: self._set_subtab(k))
            self._subtab_buttons[key] = btn
            bar.addWidget(btn)

        bar.addSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search DeFiLlama protocols, chains, pools...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMaximumWidth(280)
        self.search_input.textChanged.connect(lambda _: self._render_table())
        bar.addWidget(self.search_input)

        self.category_combo = QComboBox()
        self.category_combo.addItem("All Categories", "")
        self.category_combo.setMinimumWidth(145)
        self.category_combo.currentIndexChanged.connect(lambda _: self._render_table())
        bar.addWidget(self.category_combo)

        self.chk_stable_only = QCheckBox("Stablecoins Only")
        self.chk_stable_only.toggled.connect(lambda _: self._render_table())
        self.chk_stable_only.hide()
        bar.addWidget(self.chk_stable_only)

        self.chk_no_il = QCheckBox("No IL Risk")
        self.chk_no_il.toggled.connect(lambda _: self._render_table())
        self.chk_no_il.hide()
        bar.addWidget(self.chk_no_il)

        bar.addStretch()

        self.status_lbl = QLabel("Powered by DeFiLlama API")
        self.status_lbl.setObjectName("MutedLabel")
        bar.addWidget(self.status_lbl)

        global_btn = QPushButton("Global TVL")
        global_btn.clicked.connect(self._show_global_tvl)
        bar.addWidget(global_btn)

        root.addLayout(bar)

        # Split Workspace: Table (Left) + TVL Chart & Inspector (Right)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_table_panel())
        splitter.addWidget(self._build_detail_panel())
        splitter.setSizes([790, 470])
        root.addWidget(splitter, 1)

    def _build_summary_strip(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        def _card(title_text: str) -> tuple[QFrame, QLabel, QLabel]:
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
            sub = QLabel("Loading...")
            sub.setObjectName("CardSub")
            v.addWidget(t)
            v.addWidget(val)
            v.addWidget(sub)
            return card, val, sub

        c1, self.kpi_tvl_val, self.kpi_tvl_sub = _card("Total DeFi TVL")
        c2, self.kpi_chain_val, self.kpi_chain_sub = _card("Top Chain")
        c3, self.kpi_proto_val, self.kpi_proto_sub = _card("Top Protocol")
        c4, self.kpi_stable_val, self.kpi_stable_sub = _card("Stablecoins MCap")

        for c in (c1, c2, c3, c4):
            c.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(c)
        return row

    def _build_table_panel(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("TableContainer")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, 7)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(False)
        self.table.setItemDelegate(_PreserveColorDelegate(self.table))
        self.table.cellClicked.connect(self._on_row_clicked)

        lay.addWidget(self.table)
        return frame

    def _build_detail_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("DetailPanel")
        panel.setMinimumWidth(370)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        # Header
        top = QHBoxLayout()
        top.setSpacing(10)
        self.detail_badge = CoinBadge("TVL", "#3B82F6", size=40)
        tcol = QVBoxLayout()
        tcol.setSpacing(1)
        self.detail_title = QLabel("All Chains DeFi TVL")
        self.detail_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.detail_sub = QLabel("DeFiLlama Global Overview")
        self.detail_sub.setObjectName("MutedLabel")
        tcol.addWidget(self.detail_title)
        tcol.addWidget(self.detail_sub)

        pill = QLabel("DeFiLlama")
        pill.setObjectName("StatusPill")
        top.addWidget(self.detail_badge)
        top.addLayout(tcol, 1)
        top.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        # Big TVL metric
        val_row = QHBoxLayout()
        val_row.setSpacing(10)
        self.detail_metric = QLabel("—")
        self.detail_metric.setObjectName("DetailPrice")
        self.detail_metric.setFont(QFont("JetBrains Mono", 20, QFont.Weight.Bold))
        self.detail_change = QLabel("")
        val_row.addWidget(self.detail_metric)
        val_row.addWidget(self.detail_change, 0, Qt.AlignmentFlag.AlignVCenter)
        val_row.addStretch()
        lay.addLayout(val_row)

        # Timeframe buttons
        tf_row = QHBoxLayout()
        tf_row.setSpacing(4)
        self._range_btns: Dict[str, QPushButton] = {}
        for rk, lbl in (("30d", "30D"), ("90d", "90D"), ("1y", "1Y"), ("all", "ALL")):
            btn = QPushButton(lbl)
            btn.setObjectName("RangeButton")
            btn.setProperty("active", rk == self._chart_range)
            btn.clicked.connect(lambda _=False, r=rk: self._set_chart_range(r))
            self._range_btns[rk] = btn
            tf_row.addWidget(btn)
        tf_row.addStretch()
        self.chart_meta_lbl = QLabel("Historical TVL")
        self.chart_meta_lbl.setObjectName("MutedLabel")
        tf_row.addWidget(self.chart_meta_lbl)
        lay.addLayout(tf_row)

        # Interactive QPainter Chart
        self.chart_widget = PriceChartWidget()
        self.chart_widget.set_compact_values(True)
        lay.addWidget(self.chart_widget, 1)

        # Stats Grid (2x2)
        grid = QGridLayout()
        grid.setSpacing(8)
        self._stat_titles: Dict[str, QLabel] = {}
        self._stat_vals: Dict[str, QLabel] = {}
        for key, default_t, r, c in (
            ("s1", "Category / Type", 0, 0),
            ("s2", "24h Change", 0, 1),
            ("s3", "7d Change", 1, 0),
            ("s4", "Chains / Share", 1, 1),
        ):
            box = QFrame()
            box.setObjectName("StatBox")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.setSpacing(2)
            t = QLabel(default_t)
            t.setObjectName("CardTitle")
            v = QLabel("—")
            v.setFont(self._mono_bold)
            bl.addWidget(t)
            bl.addWidget(v)
            self._stat_titles[key] = t
            self._stat_vals[key] = v
            grid.addWidget(box, r, c)
        lay.addLayout(grid)

        # Protocol Chain Breakdown / Note
        self.breakdown_lbl = QLabel("Select any protocol or chain to inspect historical TVL.")
        self.breakdown_lbl.setObjectName("MutedLabel")
        self.breakdown_lbl.setWordWrap(True)
        lay.addWidget(self.breakdown_lbl)

        # Bridge Action: Track Token in Markets
        self.track_btn = QPushButton("+ Track Token in Markets")
        self.track_btn.setObjectName("PrimaryButton")
        self.track_btn.clicked.connect(self._on_track_clicked)
        self.track_btn.hide()
        lay.addWidget(self.track_btn)

        return panel

    # ---------- Signals ----------
    def _connect_signals(self) -> None:
        self.client.protocolsReady.connect(self._on_protocols)
        self.client.chainsReady.connect(self._on_chains)
        self.client.stablecoinsReady.connect(self._on_stablecoins)
        self.client.yieldsReady.connect(self._on_yields)
        self.client.tvlHistoryReady.connect(self._on_history_ready)
        self.client.errorOccurred.connect(self._on_error)

    def _on_protocols(self, rows: List[Dict[str, Any]]) -> None:
        self._protocols = rows
        self._rebuild_category_dropdown()
        self._refresh_summary()
        if self._active_tab == "protocols":
            self._render_table()
        self.status_lbl.setText(f"{len(rows):,} protocols · DeFiLlama")

    def _on_chains(self, rows: List[Dict[str, Any]]) -> None:
        self._chains = rows
        self._refresh_summary()
        if self._active_tab == "chains":
            self._render_table()

    def _on_stablecoins(self, rows: List[Dict[str, Any]]) -> None:
        self._stablecoins = rows
        self._refresh_summary()
        if self._active_tab == "stablecoins":
            self._render_table()

    def _on_yields(self, rows: List[Dict[str, Any]]) -> None:
        self._yields = rows
        if self._active_tab == "yields":
            self._render_table()
            self.status_lbl.setText(f"{len(rows):,} liquid pools (TVL ≥ $1M) · DeFiLlama")

    def _on_error(self, section: str, msg: str) -> None:
        self.status_lbl.setText(f"DeFiLlama ({section}): {msg[:48]}")
        if section == "history":
            self.chart_widget.set_loading(False)

    def _rebuild_category_dropdown(self) -> None:
        prev = self.category_combo.currentData() or ""
        counts: Dict[str, int] = {}
        for p in self._protocols[:500]:
            c = p["category"]
            counts[c] = counts.get(c, 0) + 1
        top_cats = [k for k, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:18]]

        self.category_combo.blockSignals(True)
        self.category_combo.clear()
        self.category_combo.addItem("All Categories", "")
        for c in top_cats:
            self.category_combo.addItem(c, c)
        idx = self.category_combo.findData(prev)
        if idx >= 0:
            self.category_combo.setCurrentIndex(idx)
        self.category_combo.blockSignals(False)

    # ---------- Sub-tab switching ----------
    def _set_subtab(self, key: str) -> None:
        if key == self._active_tab:
            return
        self._active_tab = key
        for k, btn in self._subtab_buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.category_combo.setVisible(key == "protocols")
        self.chk_stable_only.setVisible(key == "yields")
        self.chk_no_il.setVisible(key == "yields")

        if key == "yields" and not self._yields_loaded:
            self._yields_loaded = True
            self.status_lbl.setText("Loading DeFiLlama yield pools...")
            self.client.fetch_yields()

        self._render_table()

    # ---------- KPI Summary ----------
    def _refresh_summary(self) -> None:
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        if self._chains:
            total_tvl = sum(c["tvl"] for c in self._chains)
            self.kpi_tvl_val.setText(format_money(total_tvl, cur, self.store.fx_rates, compact=True))
            self.kpi_tvl_sub.setText(f"Across {len(self._chains)} chains")

            top_c = self._chains[0]
            self.kpi_chain_val.setText(top_c["name"])
            tvl_s = format_money(top_c["tvl"], cur, self.store.fx_rates, compact=True)
            self.kpi_chain_sub.setText(f"{tvl_s} ({top_c['share']:.1f}% share)")

        if self._protocols:
            top_p = self._protocols[0]
            self.kpi_proto_val.setText(top_p["name"])
            tvl_s = format_money(top_p["tvl"], cur, self.store.fx_rates, compact=True)
            chg = top_p.get("change_1d")
            chg_txt = f" ({format_percent(chg)})" if chg is not None else ""
            self.kpi_proto_sub.setText(f"{tvl_s}{chg_txt}")
            if chg is not None:
                c = pal["green"] if chg >= 0 else pal["red"]
                self.kpi_proto_sub.setStyleSheet(f"color: {c}; font-weight: 600;")

        if self._stablecoins:
            total_st = sum(s["circulating"] for s in self._stablecoins)
            self.kpi_stable_val.setText(format_money(total_st, cur, self.store.fx_rates, compact=True))
            top_s = self._stablecoins[0]
            dom = (top_s["circulating"] / total_st * 100.0) if total_st > 0 else 0.0
            self.kpi_stable_sub.setText(f"{top_s['symbol']} dominance: {dom:.1f}%")

    # ---------- Table Rendering ----------
    def _render_table(self) -> None:
        q = self.search_input.text().strip().lower()
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        self.table.setSortingEnabled(False)
        self.table.clearContents()
        self.table.setRowCount(0)
        self._visible_rows = []

        if self._active_tab == "protocols":
            cat_filter = self.category_combo.currentData() or ""
            rows = [
                p
                for p in self._protocols
                if (not cat_filter or p["category"] == cat_filter)
                and (
                    not q
                    or q in p["name"].lower()
                    or q in p["symbol"].lower()
                    or q in p["category"].lower()
                    or any(q in ch.lower() for ch in p["chains"])
                )
            ][:150]
            self._visible_rows = rows
            self._setup_columns(
                ["#", "Protocol", "Category", "Chains", "TVL", "1D %", "7D %"],
                stretch_col=1,
            )
            self.table.setRowCount(len(rows))
            for i, p in enumerate(rows):
                self._set_cell(i, 0, str(i + 1), i + 1, align_right=False, color=pal["text_muted"])
                label = f"{p['name']} ({p['symbol']})" if p["symbol"] and p["symbol"] != "-" else p["name"]
                self._set_cell(i, 1, label, label, align_right=False, bold=True)
                self._set_cell(i, 2, p["category"], p["category"], align_right=False, color=pal["text_secondary"])
                chains_txt = ", ".join(p["chains"][:3]) + (f" +{len(p['chains']) - 3}" if len(p["chains"]) > 3 else "")
                self._set_cell(i, 3, chains_txt or "—", len(p["chains"]), align_right=False, color=pal["text_secondary"])
                self._set_cell(i, 4, format_money(p["tvl"], cur, self.store.fx_rates, compact=True), p["tvl"], bold=True)
                self._set_pct_cell(i, 5, p["change_1d"], pal)
                self._set_pct_cell(i, 6, p["change_7d"], pal)

        elif self._active_tab == "chains":
            rows = [
                c
                for c in self._chains
                if not q or q in c["name"].lower() or q in c["symbol"].lower()
            ][:120]
            self._visible_rows = rows
            self._setup_columns(["#", "Chain", "Token", "DeFi TVL", "Share %"], stretch_col=1)
            self.table.setRowCount(len(rows))
            for i, c in enumerate(rows):
                self._set_cell(i, 0, str(i + 1), i + 1, align_right=False, color=pal["text_muted"])
                self._set_cell(i, 1, c["name"], c["name"], align_right=False, bold=True)
                self._set_cell(i, 2, c["symbol"] or "—", c["symbol"], align_right=False, color=pal["text_secondary"])
                self._set_cell(i, 3, format_money(c["tvl"], cur, self.store.fx_rates, compact=True), c["tvl"], bold=True)
                self._set_cell(i, 4, f"{c['share']:.2f}%", c["share"], color=pal["accent"])

        elif self._active_tab == "stablecoins":
            rows = [
                s
                for s in self._stablecoins
                if not q or q in s["name"].lower() or q in s["symbol"].lower()
            ][:100]
            self._visible_rows = rows
            self._setup_columns(
                ["#", "Stablecoin", "Peg", "Price", "Market Cap", "1D %", "7D %"],
                stretch_col=1,
            )
            self.table.setRowCount(len(rows))
            for i, s in enumerate(rows):
                self._set_cell(i, 0, str(i + 1), i + 1, align_right=False, color=pal["text_muted"])
                self._set_cell(i, 1, f"{s['name']} ({s['symbol']})", s["name"], align_right=False, bold=True)
                self._set_cell(i, 2, s["peg_type"], s["peg_type"], align_right=False, color=pal["text_secondary"])
                price = s["price"]
                p_color = pal["text"]
                if price is not None and s["peg_type"] == "USD" and abs(price - 1.0) >= 0.005:
                    p_color = pal["amber"] if abs(price - 1.0) < 0.02 else pal["red"]
                self._set_cell(i, 3, format_money(price, "USD") if price else "—", price or 0.0, color=p_color)
                self._set_cell(i, 4, format_money(s["circulating"], cur, self.store.fx_rates, compact=True), s["circulating"], bold=True)
                self._set_pct_cell(i, 5, s["change_1d"], pal)
                self._set_pct_cell(i, 6, s["change_7d"], pal)

        elif self._active_tab == "yields":
            stable_only = self.chk_stable_only.isChecked()
            no_il = self.chk_no_il.isChecked()
            rows = [
                y
                for y in self._yields
                if (not stable_only or y["stablecoin"])
                and (not no_il or y["il_risk"] == "no")
                and (
                    not q
                    or q in y["symbol"].lower()
                    or q in y["project"].lower()
                    or q in y["chain"].lower()
                )
            ][:150]
            self._visible_rows = rows
            self._setup_columns(
                ["Pool", "Project", "Chain", "TVL", "Total APY", "Base / Reward", "IL Risk"],
                stretch_col=0,
            )
            self.table.setRowCount(len(rows))
            for i, y in enumerate(rows):
                self._set_cell(i, 0, y["symbol"], y["symbol"], align_right=False, bold=True)
                self._set_cell(i, 1, y["project"], y["project"], align_right=False, color=pal["text_secondary"])
                self._set_cell(i, 2, y["chain"], y["chain"], align_right=False, color=pal["text_secondary"])
                self._set_cell(i, 3, format_money(y["tvl"], cur, self.store.fx_rates, compact=True), y["tvl"], bold=True)
                self._set_cell(i, 4, f"{y['apy']:.2f}%", y["apy"], bold=True, color=pal["green"])
                br = f"{y['apy_base']:.2f}% / {y['apy_reward']:.2f}%"
                self._set_cell(i, 5, br, y["apy_base"], color=pal["text_secondary"])
                il_col = pal["amber"] if y["il_risk"] == "yes" else pal["green"]
                self._set_cell(i, 6, y["il_risk"].upper(), y["il_risk"], align_right=False, color=il_col)

        if self._active_tab == "yields":
            self.table.horizontalHeader().setSortIndicator(3, Qt.SortOrder.DescendingOrder)
        else:
            self.table.horizontalHeader().setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)

    def _setup_columns(self, headers: List[str], *, stretch_col: int) -> None:
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        hdr = self.table.horizontalHeader()
        hdr.setHighlightSections(False)
        for idx in range(len(headers)):
            mode = (
                QHeaderView.ResizeMode.Stretch
                if idx == stretch_col
                else QHeaderView.ResizeMode.ResizeToContents
            )
            hdr.setSectionResizeMode(idx, mode)

    def _set_cell(
        self,
        row: int,
        col: int,
        text: str,
        sort_val: Any,
        *,
        align_right: bool = True,
        bold: bool = False,
        color: Optional[str] = None,
    ) -> None:
        item = _NumericItem(text)
        item.setData(Qt.ItemDataRole.UserRole, sort_val)
        item.setData(Qt.ItemDataRole.UserRole + 1, row)
        if align_right:
            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setFont(self._mono_bold if bold else self._mono_font)
        elif bold:
            f = QFont("Inter", 10, QFont.Weight.Bold)
            item.setFont(f)
        if color:
            item.setForeground(QColor(color))
        self.table.setItem(row, col, item)

    def _set_pct_cell(self, row: int, col: int, pct: Optional[float], pal: Dict[str, str]) -> None:
        if pct is None or not math.isfinite(pct):
            self._set_cell(row, col, "—", -1e9, color=pal["text_muted"])
        else:
            c = pal["green"] if pct >= 0 else pal["red"]
            self._set_cell(row, col, format_percent(pct), pct, bold=True, color=c)

    # ---------- Selection & Historical TVL Inspector ----------
    def _on_row_clicked(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if not item:
            return
        orig_idx = item.data(Qt.ItemDataRole.UserRole + 1)
        if not isinstance(orig_idx, int) or orig_idx >= len(self._visible_rows):
            return
        rec = self._visible_rows[orig_idx]
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        if self._active_tab == "protocols":
            sym = rec["symbol"] if rec["symbol"] and rec["symbol"] != "-" else rec["name"][:3].upper()
            self.detail_badge.set_coin(sym, hash_color(rec["name"]))
            self.detail_title.setText(rec["name"])
            self.detail_sub.setText(f"{rec['category']} · {len(rec['chains'])} chain(s)")
            self.detail_metric.setText(format_money(rec["tvl"], cur, self.store.fx_rates, compact=True))
            self._set_detail_change(rec.get("change_1d"), pal)

            self._set_stat("s1", "Category", rec["category"])
            self._set_stat("s2", "1D Change", format_percent(rec.get("change_1d")))
            self._set_stat("s3", "7D Change", format_percent(rec.get("change_7d")))
            mcap_s = format_money(rec.get("mcap"), cur, self.store.fx_rates, compact=True) if rec.get("mcap") else "—"
            self._set_stat("s4", "Token MCap", mcap_s)
            self.breakdown_lbl.setText("Loading chain TVL breakdown...")
            self._update_track_button(rec.get("gecko_id", ""), sym, rec["name"])

            self._active_hist_key = f"protocol:{rec['slug']}"
            self.chart_widget.set_loading(True)
            self.client.fetch_protocol_tvl_history(rec["slug"], rec["name"])

        elif self._active_tab == "chains":
            sym = rec["symbol"] or rec["name"][:3].upper()
            self.detail_badge.set_coin(sym, hash_color(rec["name"]))
            self.detail_title.setText(rec["name"])
            self.detail_sub.setText(f"Blockchain · Native Token: {rec['symbol'] or 'N/A'}")
            self.detail_metric.setText(format_money(rec["tvl"], cur, self.store.fx_rates, compact=True))
            self._set_detail_change(None, pal)

            self._set_stat("s1", "Native Token", rec["symbol"] or "—")
            self._set_stat("s2", "Global Share", f"{rec['share']:.2f}%")
            self._set_stat("s3", "DeFi TVL", format_money(rec["tvl"], cur, self.store.fx_rates, compact=True))
            self._set_stat("s4", "Source", "DeFiLlama")
            self.breakdown_lbl.setText(f"Showing historical DeFi TVL locked on {rec['name']}.")
            self._update_track_button(rec.get("gecko_id", ""), sym, rec["name"])

            self._active_hist_key = f"chain:{rec['name']}"
            self.chart_widget.set_loading(True)
            self.client.fetch_chain_tvl_history(rec["name"])

        elif self._active_tab == "stablecoins":
            sym = rec["symbol"]
            self.detail_badge.set_coin(sym, hash_color(sym))
            self.detail_title.setText(f"{rec['name']} ({sym})")
            self.detail_sub.setText(f"Pegged {rec['peg_type']} · {rec['peg_mechanism'] or 'Stablecoin'}")
            self.detail_metric.setText(format_money(rec["circulating"], cur, self.store.fx_rates, compact=True))
            self._set_detail_change(rec.get("change_7d"), pal, suffix="(7d)")

            self._set_stat("s1", "Peg Price", format_money(rec.get("price"), "USD") if rec.get("price") else "—")
            self._set_stat("s2", "1D Supply", format_percent(rec.get("change_1d")))
            self._set_stat("s3", "7D Supply", format_percent(rec.get("change_7d")))
            self._set_stat("s4", "30D Supply", format_percent(rec.get("change_30d")))
            self.breakdown_lbl.setText(f"Circulating supply tracked across DeFi chains for {rec['name']}.")
            self._update_track_button(rec.get("gecko_id", ""), sym, rec["name"])

        elif self._active_tab == "yields":
            self.detail_badge.set_coin(rec["chain"][:3].upper(), hash_color(rec["project"]))
            self.detail_title.setText(f"{rec['symbol']} · {rec['project']}")
            self.detail_sub.setText(f"Yield Pool on {rec['chain']}")
            self.detail_metric.setText(f"{rec['apy']:.2f}% APY")
            self._set_detail_change(None, pal)

            self._set_stat("s1", "Pool TVL", format_money(rec["tvl"], cur, self.store.fx_rates, compact=True))
            self._set_stat("s2", "Base APY", f"{rec['apy_base']:.2f}%")
            self._set_stat("s3", "Reward APY", f"{rec['apy_reward']:.2f}%")
            self._set_stat("s4", "IL Risk", rec["il_risk"].upper())
            self.breakdown_lbl.setText(
                f"Pool on {rec['chain']} via {rec['project']}. "
                f"{'Stablecoin pool.' if rec['stablecoin'] else 'Volatile asset pool.'}"
            )
            self._update_track_button("", "", "")

            self._active_hist_key = f"chain:{rec['chain']}"
            self.chart_widget.set_loading(True)
            self.client.fetch_chain_tvl_history(rec["chain"])

    def _show_global_tvl(self) -> None:
        self._active_hist_key = "global"
        self.detail_badge.set_coin("TVL", "#3B82F6")
        self.detail_title.setText("All Chains DeFi TVL")
        self.detail_sub.setText("DeFiLlama Global Overview")
        self._update_track_button("", "", "")
        self.chart_widget.set_loading(True)
        self.client.fetch_global_tvl_history()

    def _on_history_ready(self, key: str, title: str, points: list, meta: dict) -> None:
        if key != self._active_hist_key:
            return
        self._raw_hist_points = points
        cur = self.store.prefs.get("currency", "USD")
        pal = get_palette(self.store.prefs.get("theme", "dark"))

        if key == "global" and points:
            latest = points[-1]["price"]
            prev = points[-2]["price"] if len(points) >= 2 else latest
            chg = ((latest - prev) / prev * 100.0) if prev > 0 else 0.0
            self.detail_title.setText(title)
            self.detail_metric.setText(format_money(latest, cur, self.store.fx_rates, compact=True))
            self._set_detail_change(chg, pal)
            self._set_stat("s1", "Scope", "All DeFi Chains")
            self._set_stat("s2", "24h Change", format_percent(chg))
            if len(points) >= 8 and points[-8]["price"] > 0:
                chg7 = (latest - points[-8]["price"]) / points[-8]["price"] * 100.0
                self._set_stat("s3", "7D Change", format_percent(chg7))
            self._set_stat("s4", "Chains", str(len(self._chains) or "—"))
            self.breakdown_lbl.setText("Global Total Value Locked across all blockchains tracked by DeFiLlama.")

        elif meta.get("chain_tvls"):
            parts = [
                f"{ch}: {format_money(val, cur, self.store.fx_rates, compact=True)}"
                for ch, val in meta["chain_tvls"]
            ]
            self.breakdown_lbl.setText("Top Chains:  " + "  ·  ".join(parts))

        self._apply_chart_range()

    def _set_chart_range(self, range_key: str) -> None:
        if range_key == self._chart_range:
            return
        self._chart_range = range_key
        for k, btn in self._range_btns.items():
            btn.setProperty("active", k == range_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._apply_chart_range()

    def _apply_chart_range(self) -> None:
        cur = self.store.prefs.get("currency", "USD")
        self.chart_widget.set_currency(cur, self.store.fx_rates)
        if not self._raw_hist_points:
            self.chart_widget.set_data([], self._chart_range)
            return
        days_map = {"30d": 30, "90d": 90, "1y": 365}
        days = days_map.get(self._chart_range)
        if days is not None:
            cutoff_ms = (time.time() - days * 86400.0) * 1000.0
            filtered = [p for p in self._raw_hist_points if p["t"] >= cutoff_ms]
            pts = filtered if len(filtered) >= 2 else self._raw_hist_points
        else:
            pts = self._raw_hist_points
        self.chart_widget.set_data(pts, self._chart_range)

    def _set_stat(self, key: str, title: str, value: str) -> None:
        self._stat_titles[key].setText(title)
        self._stat_vals[key].setText(value)

    def _set_detail_change(
        self, pct: Optional[float], pal: Dict[str, str], *, suffix: str = "(24h)"
    ) -> None:
        if pct is None or not math.isfinite(pct):
            self.detail_change.setText("")
            self.detail_change.setStyleSheet("")
            return
        is_up = pct >= 0
        fg = pal["green"] if is_up else pal["red"]
        bg = pal["green_bg"] if is_up else pal["red_bg"]
        self.detail_change.setText(f"{'▲' if is_up else '▼'} {format_percent(pct)} {suffix}")
        self.detail_change.setStyleSheet(
            f"color: {fg}; background-color: {bg}; font-size: 12px; font-weight: 700; "
            "padding: 3px 8px; border-radius: 6px;"
        )

    def _update_track_button(self, gecko_id: str, symbol: str, name: str) -> None:
        gid = (gecko_id or "").strip().lower()
        if not gid:
            self._selected_trackable = None
            self.track_btn.hide()
            return
        cat = find_catalog_coin(gid) or find_catalog_coin(symbol)
        final_sym = (cat["symbol"] if cat else symbol).upper()
        final_name = cat["name"] if cat else name
        self._selected_trackable = {"id": gid, "symbol": final_sym, "name": final_name}
        if self.store.has_coin(gid):
            self.track_btn.setText(f"✓ {final_sym} is in Markets Watchlist")
            self.track_btn.setEnabled(False)
        else:
            self.track_btn.setText(f"+ Track {final_sym} in Markets")
            self.track_btn.setEnabled(True)
        self.track_btn.show()

    def _on_track_clicked(self) -> None:
        if not self._selected_trackable:
            return
        self.trackTokenRequested.emit(dict(self._selected_trackable))
        sym = self._selected_trackable["symbol"]
        self.track_btn.setText(f"✓ {sym} added to Markets")
        self.track_btn.setEnabled(False)
