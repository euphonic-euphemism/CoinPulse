"""Custom QPainter sparkline and coin badge widgets."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QWidget


class CoinBadge(QWidget):
    """Crisp circular monochrome-accent badge displaying a coin's ticker."""

    def __init__(
        self,
        symbol: str,
        color_hex: str = "#38BDF8",
        size: int = 34,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._symbol = symbol.upper()
        self._color = QColor(color_hex)
        self._dark_theme = True
        self.setFixedSize(size, size)

    def set_coin(self, symbol: str, color_hex: str) -> None:
        self._symbol = symbol.upper()
        self._color = QColor(color_hex)
        self.update()

    def set_dark_theme(self, is_dark: bool) -> None:
        self._dark_theme = is_dark
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)

        bg = QColor(self._color)
        bg.setAlpha(38 if self._dark_theme else 30)
        p.setBrush(bg)
        border = QColor(self._color)
        border.setAlpha(140 if self._dark_theme else 170)
        p.setPen(QPen(border, 1.4))
        p.drawEllipse(rect)

        label = self._symbol[:4]
        font = QFont("Inter", 8 if len(label) >= 4 else 9, QFont.Weight.Bold)
        p.setFont(font)
        text_color = self._color.lighter(135) if self._dark_theme else self._color.darker(130)
        p.setPen(text_color)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)


class SparklineWidget(QWidget):
    """Anti-aliased inline 7-day trend sparkline painted with QPainter."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._points: List[float] = []
        self._positive: bool = True
        self._green = QColor("#10B981")
        self._red = QColor("#EF4444")
        self._muted = QColor("#64748B")
        self.setMinimumSize(96, 30)
        self.setMaximumHeight(36)

    def set_colors(self, green: str, red: str, muted: str) -> None:
        self._green = QColor(green)
        self._red = QColor(red)
        self._muted = QColor(muted)
        self.update()

    def set_data(self, points: List[float], is_positive: bool) -> None:
        self._points = points
        self._positive = is_positive
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        if len(self._points) < 2:
            pen = QPen(self._muted, 1.2, Qt.PenStyle.DashLine)
            pen.setColor(QColor(self._muted.red(), self._muted.green(), self._muted.blue(), 80))
            p.setPen(pen)
            p.drawLine(QPointF(4, h / 2), QPointF(w - 4, h / 2))
            return

        # Downsample cleanly for sharp rendering
        pts = self._points
        if len(pts) > 48:
            step = max(1, len(pts) // 48)
            sampled = pts[::step]
            if sampled[-1] != pts[-1]:
                sampled.append(pts[-1])
            pts = sampled

        lo = min(pts)
        hi = max(pts)
        span = (hi - lo) or 1.0
        pad_x = 3.0
        pad_y = 4.0
        plot_w = max(1.0, w - pad_x * 2)
        plot_h = max(1.0, h - pad_y * 2)

        coords = [
            QPointF(
                pad_x + (i / (len(pts) - 1)) * plot_w,
                pad_y + (1.0 - (val - lo) / span) * plot_h,
            )
            for i, val in enumerate(pts)
        ]

        line_color = self._green if self._positive else self._red

        line_path = QPainterPath(coords[0])
        for pt in coords[1:]:
            line_path.lineTo(pt)

        area_path = QPainterPath(line_path)
        area_path.lineTo(coords[-1].x(), h - 1.0)
        area_path.lineTo(coords[0].x(), h - 1.0)
        area_path.closeSubpath()

        grad = QLinearGradient(0, pad_y, 0, h)
        c_top = QColor(line_color)
        c_top.setAlpha(68)
        c_bot = QColor(line_color)
        c_bot.setAlpha(0)
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(1.0, c_bot)
        p.fillPath(area_path, grad)

        pen = QPen(line_color, 1.75)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(line_path)
