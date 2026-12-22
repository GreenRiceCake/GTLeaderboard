"""Explicit palettes for native popups as well as widgets styled with Qt CSS."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def set_palette(app, dark, lime=False):
    palette = QPalette(app.style().standardPalette())
    roles = QPalette.ColorRole
    colors = {
        roles.Window: "#131f2d" if dark else "#f3f5f8",
        roles.Base: "#1e3043" if dark else "#ffffff",
        roles.AlternateBase: "#23374a" if dark else "#f7f9fc",
        roles.Button: "#24384c" if dark else "#eaf0f5",
        roles.Highlight: "#126b68" if dark else "#d9eee9",
        roles.HighlightedText: "#ffffff" if dark else "#123c3a",
        roles.ToolTipBase: "#203247" if dark else "#ffffff",
        roles.Link: "#62daca" if dark else "#00736d",
        roles.PlaceholderText: "#acc0d3" if dark else "#61748a",
    }
    for role in (roles.Text, roles.WindowText, roles.ButtonText, roles.ToolTipText):
        colors[role] = "#edf4fc" if dark else "#1d2b40"
    if lime:
        colors.update({roles.Window: "#111511", roles.Base: "#191e19", roles.AlternateBase: "#202620",
                       roles.Button: "#282f26", roles.Highlight: "#daec66", roles.HighlightedText: "#111511",
                       roles.Text: "#eeeee5", roles.WindowText: "#eeeee5", roles.ButtonText: "#eeeee5",
                       roles.Link: "#daec66", roles.ToolTipBase: "#232923", roles.PlaceholderText: "#b9bfb3"})
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    for role in (roles.Text, roles.ButtonText, roles.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#95a9bc" if dark else "#697586"))
    app.setPalette(palette)


COMMON = """
QMenuBar, QMenu, QListWidget, QComboBox QAbstractItemView, QAbstractItemView#courseChoices {
    background-color: palette(base); color: palette(text);
    selection-background-color: palette(highlight); selection-color: palette(highlighted-text);
}
QMenuBar::item:selected, QMenu::item:selected, QListWidget::item:selected,
QComboBox QAbstractItemView::item:selected, QAbstractItemView#courseChoices::item:selected {
    background-color: palette(highlight); color: palette(highlighted-text);
}
QComboBox QAbstractItemView, QAbstractItemView#courseChoices { border: 1px solid #8296ab; }
QComboBox QAbstractItemView::item, QAbstractItemView#courseChoices::item { padding: 5px 9px; min-height: 20px; }
QComboBox { combobox-popup: 0; }
QMenu { padding: 4px; border: 1px solid #8296ab; }
QMenu::item { padding: 6px 24px; }
QTableView#totals { background: #edf8f5; alternate-background-color: #e5f2ef;
    border: 1px solid #dce3eb; border-left: 2px solid #9fc9c1; gridline-color: #dcebe6; }
QTableView#totals::item { padding: 4px; }
QTableView#totals::item:selected { background: #bcded5; color: #123c3a; }
QTableView#totals QHeaderView::section { background: #dcefe9; color: #006b66; }
QLabel#planned { background: #e7f3ef; color: #006b66; font-weight: bold; padding: 5px; }
QToolButton#courseArrow { border: none; background: palette(button); color: palette(button-text); }
"""

DARK = """
QMainWindow, QDialog, QWizard, QWizardPage { background: #131f2d; }
QWidget, QLabel#brand { color: #edf4fc; }
QLabel#subtitle, QLabel#ocrCommitHint, QTabBar::tab { color: #b4c7db; }
QLabel#metrics { background: #243952; }
QTabBar::tab:selected { color: #62dfcc; border-bottom: 3px solid #62dfcc; }
QGroupBox { border-color: #40566b; }
QPushButton, QFrame#ocrCommitPanel, QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background: #1e3043; border-color: #516b81; color: #edf4fc;
}
QPushButton:hover { background: #324e64; }
QPushButton:disabled, QPushButton#primary:disabled { background: #263647; border-color: #405060; color: #95a9bc; }
QTableWidget { background: #1e3043; alternate-background-color: #23374a; border-color: #40566b; gridline-color: #364c62; }
QTableWidget::item:selected, QTableView#totals::item:selected { background: #126b68; color: white; }
QHeaderView::section { background: #2a4055; color: #edf4fc; border-color: #40566b; }
QTableView#totals { background: #193a40; alternate-background-color: #1d4248; border-color: #35575d; gridline-color: #35575d; }
QTableView#totals QHeaderView::section, QLabel#planned { background: #1c4b4e; color: #73ead9; }
"""


RACING_LIME = """
QMainWindow, QDialog, QWizard, QWizardPage { background: #111511; }
QWidget { color: #eeeee5; }
QLabel#brand { font-family: 'Arial Narrow', 'Arial'; font-size: 33px; font-weight: bold; color: #eeeee5; }
QLabel#subtitle, QLabel#ocrCommitHint, QTabBar::tab { color: #bdc4b8; }
QLabel#metrics { background: #daec66; color: #111511; font-size: 16px; font-weight: bold; padding: 15px 18px; border-radius: 0; }
QTabBar::tab:selected { color: #daec66; border-bottom: 3px solid #daec66; }
QGroupBox { border-color: #50584c; }
QGroupBox::title { color: #daec66; }
QPushButton, QFrame#ocrCommitPanel, QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background: #191e19; color: #eeeee5; border-color: #57604f; border-radius: 2px;
}
QPushButton:hover:enabled { background: #323b2c; border-color: #daec66; }
QPushButton#primary { background: #daec66; color: #111511; border: 1px solid #daec66; }
QPushButton#primary:hover:enabled { background: #ecfc8a; }
QPushButton:disabled, QPushButton#primary:disabled { background: #2d322b; color: #9ba297; border-color: #353d32; }
QTableWidget { background: #191e19; alternate-background-color: #202620; border-color: #3c4439; gridline-color: #353d33; }
QTableWidget::item:selected, QTableView#totals::item:selected { background: #435136; color: #ffffff; }
QHeaderView::section { background: #282f26; color: #eeeee5; border-color: #515849; }
QTableView#totals { background: #283120; alternate-background-color: #2d3625; border-color: #505b42; gridline-color: #444f39; }
QTableView#totals QHeaderView::section { background: #daec66; color: #111511; }
QLabel#planned { background: #303a26; color: #daec66; }
QMenu, QComboBox QAbstractItemView, QAbstractItemView#courseChoices { border-color: #737c67; }
"""


def apply_theme(window, style, key):
    set_palette(QApplication.instance(), key in ("dark", "lime"), key == "lime")
    window.setStyleSheet(style + COMMON + {"dark": DARK, "lime": RACING_LIME}.get(key, ""))
