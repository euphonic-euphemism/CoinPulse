"""Interactive QPainter live cryptocurrency price chart with hover crosshair."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QWidget

from ..catalog import DEFAULT_FX_RATES, format_money
from ..theme import get_palette


class PriceChartWidget(QWidget):
    """High-DPI interactive area/line chart with crosshair inspection and live tick updates."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumHeight(210)

        self._points: List[Dict[str, float]] = []
        self._range_key: str = "24h"
        self._currency: str = "USD"
        self._fx_rates: Dict[str, float] = dict(DEFAULT_FX_RATES)
        self._theme: str = "dark"
        self._loading: bool = False
        self._hover_index: int = -1
        self._compact_values: bool = False

        self._pad_top = 18.0
        self._pad_right = 76.0
        self._pad_bottom = 26.0
        self._pad_left = 10.0

    def set_compact_values(self, compact: bool) -> None:
        self._compact_values = compact
        self.update()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_currency(self, currency: str, fx_rates: Dict[str, float]) -> None:
        self._currency = currency
        self._fx_rates = fx_rates
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            self._hover_index = -1
        self.update()

    def set_data(self, points: List[Dict[str, float]], range_key: str) -> None:
        self._points = [dict(pt) for pt in points]
        self._range_key = range_key
        self._loading = False
        self._hover_index = -1
        self.update()

    def append_live_tick(self, price: float, ts_ms: Optional[float] = None) -> None:
        if not self._points or price <= 0:
            return
        now_ms = ts_ms if ts_ms is not None else time.time() * 1000.0
        last = self._points[-1]
        if self._range_key == "1h" and (now_ms - last["t"]) > 15_000.0:
            self._points.append({"t": now_ms, "price": price})
            if len(self._points) > 180:
                self._points.pop(0)
        else:
            last["price"] = price
            last["t"] = max(last["t"], now_ms)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if len(self._points) < 2:
            return
        plot_w = self.width() - self._pad_left - self._pad_right
        if plot_w <= 0:
            return
        x = event.position().x()
        ratio = max(0.0, min(1.0, (x - self._pad_left) / plot_w))
        idx = int(round(ratio * (len(self._points) - 1)))
        if idx != self._hover_index:
            self._hover_index = idx
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_index != -1:
            self._hover_index = -1
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pal = get_palette(self._theme)
        w = float(self.width())
        h = float(self.height())
        plot_w = max(1.0, w - self._pad_left - self._pad_right)
        plot_h = max(1.0, h - self._pad_top - self._pad_bottom)

        if self._loading or len(self._points) < 2:
            p.setPen(QColor(pal["text_secondary"]))
            p.setFont(QFont("Inter", 10))
            msg = "Loading chart history..." if self._loading else "Waiting for price data..."
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, msg)
            return

        prices = [pt["price"] for pt in self._points]
        lo = min(prices)
        hi = max(prices)
        pad_span = (hi - lo) * 0.08 or (hi * 0.01) or 1.0
        y_min = lo - pad_span
        y_max = hi + pad_span
        y_span = y_max - y_min

        def x_of(i: int) -> float:
            return self._pad_left + (i / (len(self._points) - 1)) * plot_w

        def y_of(price: float) -> float:
            return self._pad_top + (1.0 - (price - y_min) / y_span) * plot_h

        first_price = prices[0]
        last_price = prices[-1]
        is_up = last_price >= first_price
        line_color = QColor(pal["green"] if is_up else pal["red"])

        # Horizontal grid lines & Y-axis labels
        grid_pen = QPen(QColor(pal["grid"]), 1.0)
        mono_font = QFont("JetBrains Mono", 8)
        mono_font.setStyleHint(QFont.StyleHint.Monospace)
        p.setFont(mono_font)

        rows = 4
        for i in range(rows + 1):
            y = self._pad_top + (i / rows) * plot_h
            val = y_max - (i / rows) * y_span
            p.setPen(grid_pen)
            p.drawLine(QPointF(self._pad_left, y), QPointF(self._pad_left + plot_w, y))

            p.setPen(QColor(pal["text_muted"]))
            lbl = format_money(
                val, self._currency, self._fx_rates, compact=self._compact_values
            )
            p.drawText(
                QRectF(self._pad_left + plot_w + 6, y - 9, self._pad_right - 8, 18),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                lbl,
            )

        # Open price dashed reference line
        open_y = y_of(first_price)
        ref_color = QColor(pal["text_muted"])
        ref_color.setAlpha(110)
        p.setPen(QPen(ref_color, 1.0, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(self._pad_left, open_y), QPointF(self._pad_left + plot_w, open_y))

        # Build line and gradient area paths
        coords = [QPointF(x_of(i), y_of(pt["price"])) for i, pt in enumerate(self._points)]
        line_path = QPainterPath(coords[0])
        for pt in coords[1:]:
            line_path.lineTo(pt)

        area_path = QPainterPath(line_path)
        area_path.lineTo(coords[-1].x(), self._pad_top + plot_h)
        area_path.lineTo(coords[0].x(), self._pad_top + plot_h)
        area_path.closeSubpath()

        grad = QLinearGradient(0, self._pad_top, 0, self._pad_top + plot_h)
        top_c = QColor(line_color)
        top_c.setAlpha(68)
        bot_c = QColor(line_color)
        bot_c.setAlpha(0)
        grad.setColorAt(0.0, top_c)
        grad.setColorAt(1.0, bot_c)
        p.fillPath(area_path, grad)

        pen = QPen(line_color, 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(line_path)

        # Live glowing end dot
        end_pt = coords[-1]
        halo = QColor(line_color)
        halo.setAlpha(75)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(end_pt, 6.0, 6.0)
        p.setBrush(line_color)
        p.drawEllipse(end_pt, 3.0, 3.0)

        # X-axis labels
        p.setFont(QFont("Inter", 8))
        p.setPen(QColor(pal["text_muted"]))
        x_ticks = 4
        for i in range(x_ticks + 1):
            idx = int(round((i / x_ticks) * (len(self._points) - 1)))
            dt = datetime.fromtimestamp(self._points[idx]["t"] / 1000.0)
            if self._range_key in ("1h", "24h"):
                lbl = dt.strftime("%H:%M")
            elif self._range_key in ("all", "1y"):
                lbl = dt.strftime("%b '%y")
            else:
                lbl = dt.strftime("%b %d")
            x = x_of(idx)
            align = (
                Qt.AlignmentFlag.AlignLeft
                if i == 0
                else (Qt.AlignmentFlag.AlignRight if i == x_ticks else Qt.AlignmentFlag.AlignHCenter)
            )
            box_x = x if i == 0 else (x - 56 if i == x_ticks else x - 28)
            p.drawText(
                QRectF(box_x, self._pad_top + plot_h + 6, 56, 16),
                align | Qt.AlignmentFlag.AlignVCenter,
                lbl,
            )

        # Crosshair & tooltip on hover
        if 0 <= self._hover_index < len(self._points):
            hx = coords[self._hover_index].x()
            hy = coords[self._hover_index].y()
            pt_data = self._points[self._hover_index]

            cross_c = QColor(pal["text_secondary"])
            cross_c.setAlpha(120)
            p.setPen(QPen(cross_c, 1.0, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(hx, self._pad_top), QPointF(hx, self._pad_top + plot_h))
            p.drawLine(QPointF(self._pad_left, hy), QPointF(self._pad_left + plot_w, hy))

            p.setBrush(line_color)
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.drawEllipse(QPointF(hx, hy), 4.5, 4.5)

            # Floating tooltip box
            price_str = format_money(
                pt_data["price"],
                self._currency,
                self._fx_rates,
                compact=self._compact_values,
            )
            dt = datetime.fromtimestamp(pt_data["t"] / 1000.0)
            if self._range_key in ("1h", "24h"):
                time_str = dt.strftime("%H:%M:%S")
            elif self._range_key in ("all", "1y"):
                time_str = dt.strftime("%b %d, %Y")
            else:
                time_str = dt.strftime("%b %d, %H:%M")

            tip_w = 132.0
            tip_h = 42.0
            tip_x = max(
                self._pad_left + 4.0,
                min(self._pad_left + plot_w - tip_w - 4.0, hx - tip_w / 2.0),
            )
            tip_y = self._pad_top + 4.0

            tip_rect = QRectF(tip_x, tip_y, tip_w, tip_h)
            p.setBrush(QColor(pal["tooltip_bg"]))
            p.setPen(QPen(QColor(pal["border_strong"]), 1.0))
            p.drawRoundedRect(tip_rect, 7.0, 7.0)

            p.setPen(QColor(pal["text"]))
            p.setFont(QFont("JetBrains Mono", 9, QFont.Weight.Bold))
            p.drawText(
                QRectF(tip_x + 8, tip_y + 4, tip_w - 16, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                price_str,
            )
            p.setPen(QColor(pal["text_secondary"]))
            p.setFont(QFont("Inter", 8))
            p.drawText(
                QRectF(tip_x + 8, tip_y + 22, tip_w - 16, 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                time_str,
            )
