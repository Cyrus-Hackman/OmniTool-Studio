"""Dark and Light QSS themes and color palettes for OmniTool Studio."""

DARK_PALETTE = {
    "bg_window": "#0F1117",
    "bg_sidebar": "#141821",
    "bg_card": "#1B202C",
    "bg_card_hover": "#222838",
    "bg_input": "#121620",
    "border": "#2A3142",
    "border_focus": "#4F8EF7",
    "text_primary": "#F0F4F8",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "accent": "#4F8EF7",
    "accent_hover": "#3B7CE6",
    "accent_soft": "rgba(79, 142, 247, 0.14)",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "info": "#06B6D4",
}

LIGHT_PALETTE = {
    "bg_window": "#F4F6FA",
    "bg_sidebar": "#FFFFFF",
    "bg_card": "#FFFFFF",
    "bg_card_hover": "#F8FAFC",
    "bg_input": "#F1F5F9",
    "border": "#CBD5E1",
    "border_focus": "#2563EB",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#94A3B8",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_soft": "rgba(37, 99, 235, 0.10)",
    "success": "#16A34A",
    "warning": "#D97706",
    "danger": "#DC2626",
    "info": "#0891B2",
}


def get_palette(theme: str = "dark") -> dict:
    return LIGHT_PALETTE if theme == "light" else DARK_PALETTE


def build_stylesheet(theme: str = "dark") -> str:
    p = get_palette(theme)
    return f"""
    QMainWindow, QWidget#MainContent, QDialog {{
        background-color: {p['bg_window']};
        color: {p['text_primary']};
        font-family: "Inter", "Ubuntu", "Noto Sans", "Segoe UI", sans-serif;
        font-size: 13px;
    }}

    QWidget {{
        color: {p['text_primary']};
    }}

    QScrollArea {{
        background: transparent;
        border: none;
    }}

    QWidget#Sidebar {{
        background-color: {p['bg_sidebar']};
        border-right: 1px solid {p['border']};
    }}

    QWidget#HeaderBar {{
        background-color: {p['bg_sidebar']};
        border-bottom: 1px solid {p['border']};
    }}

    QPushButton#NavButton {{
        background-color: transparent;
        color: {p['text_secondary']};
        border: none;
        border-radius: 8px;
        text-align: left;
        padding: 9px 14px;
        font-size: 13px;
        font-weight: 500;
    }}

    QPushButton#NavButton:hover {{
        background-color: {p['bg_card_hover']};
        color: {p['text_primary']};
    }}

    QPushButton#NavButton[active="true"] {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
        font-weight: 600;
    }}

    QFrame#Card, QWidget#Card {{
        background-color: {p['bg_card']};
        border: 1px solid {p['border']};
        border-radius: 12px;
    }}

    QPushButton#ActionCard {{
        background-color: {p['bg_card']};
        border: 1px solid {p['border']};
        border-radius: 12px;
        text-align: left;
        padding: 16px;
    }}

    QPushButton#ActionCard:hover {{
        background-color: {p['bg_card_hover']};
        border-color: {p['accent']};
    }}

    QPushButton {{
        background-color: {p['bg_card_hover']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        border-color: {p['accent']};
    }}

    QPushButton:disabled {{
        color: {p['text_muted']};
        background-color: {p['bg_input']};
    }}

    QPushButton#PrimaryBtn {{
        background-color: {p['accent']};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 8px 18px;
        font-weight: 600;
    }}

    QPushButton#PrimaryBtn:hover {{
        background-color: {p['accent_hover']};
    }}

    QPushButton#PrimaryBtn:disabled {{
        background-color: {p['border']};
        color: {p['text_muted']};
    }}

    QPushButton#DangerBtn {{
        background-color: rgba(239, 68, 68, 0.14);
        color: {p['danger']};
        border: 1px solid {p['danger']};
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 600;
    }}

    QPushButton#DangerBtn:hover {{
        background-color: {p['danger']};
        color: #FFFFFF;
    }}

    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {p['bg_input']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 6px 10px;
        selection-background-color: {p['accent']};
    }}

    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {p['border_focus']};
    }}

    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {p['bg_card']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        selection-background-color: {p['accent_soft']};
        selection-color: {p['accent']};
    }}

    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 10px;
        background-color: {p['bg_card']};
        top: -1px;
    }}

    QTabBar::tab {{
        background-color: transparent;
        color: {p['text_secondary']};
        padding: 9px 16px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        margin-right: 4px;
        font-weight: 500;
    }}

    QTabBar::tab:selected {{
        background-color: {p['bg_card']};
        color: {p['accent']};
        border: 1px solid {p['border']};
        border-bottom: 2px solid {p['accent']};
        font-weight: 600;
    }}

    QTabBar::tab:hover:!selected {{
        color: {p['text_primary']};
        background-color: {p['bg_card_hover']};
    }}

    QProgressBar {{
        background-color: {p['bg_input']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        text-align: center;
        height: 14px;
        color: {p['text_primary']};
        font-size: 11px;
    }}

    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 5px;
    }}

    QTableWidget, QTreeWidget, QListWidget {{
        background-color: {p['bg_input']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        gridline-color: {p['border']};
        alternate-background-color: {p['bg_card']};
    }}

    QHeaderView::section {{
        background-color: {p['bg_card']};
        color: {p['text_secondary']};
        border: none;
        border-bottom: 1px solid {p['border']};
        padding: 7px 10px;
        font-weight: 600;
    }}

    QSlider::groove:horizontal {{
        background: {p['border']};
        height: 6px;
        border-radius: 3px;
    }}

    QSlider::handle:horizontal {{
        background: {p['accent']};
        width: 16px;
        height: 16px;
        margin: -5px 0;
        border-radius: 8px;
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
    }}

    QGroupBox {{
        border: 1px solid {p['border']};
        border-radius: 10px;
        margin-top: 10px;
        padding-top: 14px;
        font-weight: 600;
        color: {p['text_secondary']};
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
    }}

    QFrame#DropZone {{
        background-color: {p['bg_input']};
        border: 2px dashed {p['border']};
        border-radius: 12px;
    }}

    QFrame#DropZone[dragOver="true"] {{
        border-color: {p['accent']};
        background-color: {p['accent_soft']};
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}

    QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 5px;
        min-height: 24px;
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    QToolTip {{
        background-color: {p['bg_card']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        padding: 6px 10px;
        border-radius: 6px;
    }}
    """
