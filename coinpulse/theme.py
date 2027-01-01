"""Obsidian Dark and Crisp Light Qt6 Style Sheets + semantic color palettes."""

from __future__ import annotations

from typing import Dict

PALETTES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#0B0E14",
        "surface": "#121722",
        "surface_alt": "#161C2A",
        "surface_hover": "#1C2436",
        "border": "#232B3E",
        "border_strong": "#303B54",
        "text": "#F1F5F9",
        "text_secondary": "#94A3B8",
        "text_muted": "#64748B",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "green": "#10B981",
        "green_bg": "rgba(16, 185, 129, 0.14)",
        "red": "#EF4444",
        "red_bg": "rgba(239, 68, 68, 0.14)",
        "amber": "#F59E0B",
        "amber_bg": "rgba(245, 158, 11, 0.15)",
        "grid": "#1E2638",
        "tooltip_bg": "#1A2233",
    },
    "light": {
        "bg": "#F4F6FA",
        "surface": "#FFFFFF",
        "surface_alt": "#F8FAFC",
        "surface_hover": "#EFF4FF",
        "border": "#E2E8F0",
        "border_strong": "#CBD5E1",
        "text": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#94A3B8",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "green": "#059669",
        "green_bg": "rgba(5, 150, 105, 0.12)",
        "red": "#DC2626",
        "red_bg": "rgba(220, 38, 38, 0.12)",
        "amber": "#D97706",
        "amber_bg": "rgba(217, 119, 6, 0.14)",
        "grid": "#E2E8F0",
        "tooltip_bg": "#FFFFFF",
    },
}


def get_palette(theme: str) -> Dict[str, str]:
    return PALETTES.get(theme, PALETTES["dark"])


def build_stylesheet(theme: str = "dark") -> str:
    p = get_palette(theme)
    return f"""
QMainWindow, QDialog {{
    background-color: {p['bg']};
    color: {p['text']};
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {p['text']};
}}

QFrame#HeaderBar {{
    background-color: {p['surface']};
    border-bottom: 1px solid {p['border']};
}}

QFrame#SummaryCard, QFrame#DetailPanel, QFrame#TableContainer {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 12px;
}}

QFrame#StatBox {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 8px;
}}

QLabel#AppTitle {{
    font-size: 17px;
    font-weight: 700;
    letter-spacing: -0.3px;
}}

QLabel#CardTitle {{
    color: {p['text_secondary']};
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}}

QLabel#CardValue {{
    font-size: 20px;
    font-weight: 700;
}}

QLabel#CardSub {{
    color: {p['text_secondary']};
    font-size: 12px;
}}

QLabel#MutedLabel {{
    color: {p['text_secondary']};
    font-size: 12px;
}}

QLabel#DetailPrice {{
    font-size: 26px;
    font-weight: 700;
}}

QLabel#StatusPill {{
    padding: 5px 11px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
}}

QLineEdit, QComboBox, QDoubleSpinBox {{
    background-color: {p['surface_alt']};
    color: {p['text']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
    selection-background-color: {p['accent']};
}}

QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {p['accent']};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox QAbstractItemView {{
    background-color: {p['surface']};
    color: {p['text']};
    border: 1px solid {p['border_strong']};
    selection-background-color: {p['surface_hover']};
    selection-color: {p['text']};
    outline: none;
}}

QPushButton {{
    background-color: {p['surface_alt']};
    color: {p['text']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 7px 13px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {p['surface_hover']};
    border-color: {p['border_strong']};
}}

QPushButton:pressed {{
    background-color: {p['border']};
}}

QPushButton#PrimaryButton {{
    background-color: {p['accent']};
    color: #FFFFFF;
    border: 1px solid {p['accent']};
    padding: 7px 15px;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {p['accent_hover']};
    border-color: {p['accent_hover']};
}}

QPushButton#DangerButton {{
    color: {p['red']};
    border: 1px solid {p['border']};
    background-color: transparent;
}}

QPushButton#DangerButton:hover {{
    background-color: {p['red_bg']};
    border-color: {p['red']};
}}

QPushButton#RangeButton {{
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    background-color: transparent;
    border: 1px solid transparent;
    color: {p['text_secondary']};
}}

QPushButton#RangeButton:hover {{
    background-color: {p['surface_hover']};
    color: {p['text']};
}}

QPushButton#RangeButton[active="true"] {{
    background-color: {p['accent']};
    color: #FFFFFF;
}}

QPushButton#ChipButton {{
    padding: 4px 10px;
    border-radius: 12px;
    font-size: 12px;
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
}}

QPushButton#ChipButton:hover {{
    border-color: {p['accent']};
    color: {p['accent']};
}}

QFrame#NavSegment {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 9px;
}}

QPushButton#NavTab {{
    background-color: transparent;
    border: none;
    border-radius: 7px;
    padding: 5px 13px;
    font-size: 12px;
    font-weight: 700;
    color: {p['text_secondary']};
}}

QPushButton#NavTab:hover {{
    color: {p['text']};
}}

QPushButton#NavTab[active="true"] {{
    background-color: {p['accent']};
    color: #FFFFFF;
}}

QCheckBox {{
    spacing: 6px;
    color: {p['text_secondary']};
    font-size: 12px;
    font-weight: 600;
}}

QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {p['border_strong']};
    background-color: {p['surface_alt']};
}}

QCheckBox::indicator:checked {{
    background-color: {p['accent']};
    border-color: {p['accent']};
}}

QTableWidget {{
    background-color: transparent;
    border: none;
    gridline-color: transparent;
    outline: none;
    selection-background-color: {p['surface_hover']};
    selection-color: {p['text']};
}}

QTableWidget::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {p['border']};
}}

QTableWidget::item:selected {{
    background-color: {p['surface_hover']};
}}

QHeaderView::section {{
    background-color: {p['surface_alt']};
    color: {p['text_secondary']};
    border: none;
    border-bottom: 1px solid {p['border']};
    padding: 9px 10px;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}}

QListWidget {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    outline: none;
    padding: 4px;
}}

QListWidget::item {{
    padding: 8px 10px;
    border-radius: 6px;
}}

QListWidget::item:selected {{
    background-color: {p['surface_hover']};
    color: {p['text']};
}}

QListWidget::item:hover {{
    background-color: {p['surface_hover']};
}}

QSplitter::handle {{
    background-color: transparent;
    width: 8px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: {p['border_strong']};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QMenu {{
    background-color: {p['surface']};
    border: 1px solid {p['border_strong']};
    border-radius: 8px;
    padding: 4px;
}}

QMenu::item {{
    padding: 6px 18px;
    border-radius: 4px;
}}

QMenu::item:selected {{
    background-color: {p['surface_hover']};
}}

QFrame#ToastBanner {{
    background-color: {p['surface']};
    border: 1px solid {p['amber']};
    border-radius: 10px;
}}
"""
