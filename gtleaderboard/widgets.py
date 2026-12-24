"""Shared desktop widgets for readable headings and searchable track choices."""

import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QCompleter, QHeaderView, QHBoxLayout, QLineEdit, QStyle, QTableView, QToolButton, QVBoxLayout, QWidget

from .domain import Round, ValidationError


class WrappedHeader(QHeaderView):
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.sectionResized.connect(self.update_height)
        self.setMinimumSectionSize(70)

    def heading_font(self):
        value = QFont(self.font())
        value.setBold(True)
        return value

    def sizeHint(self):
        height = 48
        if self.model():
            metrics = QFontMetrics(self.heading_font())
            for section in range(self.count()):
                if self.isSectionHidden(section):
                    continue
                value = self.model().headerData(section, self.orientation()) or ""
                area = metrics.boundingRect(QRect(0, 0, max(20, self.sectionSize(section) - 20), 10000), int(Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere), str(value))
                height = max(height, area.height() + 24)
        return QSize(super().sizeHint().width(), height)

    def update_height(self, *_):
        self.setFixedHeight(self.sizeHint().height())
        self.viewport().update()

    def paintSection(self, painter, rect, index):
        if not rect.isValid():
            return
        painter.save()
        painter.fillRect(rect, self.palette().button())
        painter.setPen(self.palette().mid().color())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.setPen(self.palette().buttonText().color())
        painter.setFont(self.heading_font())
        value = self.model().headerData(index, self.orientation()) or ""
        painter.drawText(rect.adjusted(10, 10, -10, -10), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere), str(value))
        painter.restore()


class FixedTotalPane(QWidget):
    """Two views of one table model, with its final column pinned on the right."""
    def __init__(self, grid, parent=None):
        super().__init__(parent)
        self.grid = grid
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(grid, 1)
        right = QWidget()
        right.setFixedWidth(128 + self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent))
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.totals = QTableView(right)
        self.totals.setModel(grid.model())
        self.totals.setSelectionModel(grid.selectionModel())
        self.totals.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.totals.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.totals.setAlternatingRowColors(True)
        self.totals.verticalHeader().hide()
        self.totals.verticalHeader().setDefaultSectionSize(grid.verticalHeader().defaultSectionSize())
        self.totals.horizontalHeader().setStretchLastSection(True)
        self.totals.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.totals.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.totals.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        grid.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.totals.setObjectName("totals")
        column.addWidget(self.totals, 1)
        # Reserve exactly the space occupied by the scrolling view's bottom bar.
        self.bottom_gap = QWidget(right)
        self.bottom_gap.setFixedHeight(0)
        column.addWidget(self.bottom_gap)
        layout.addWidget(right)
        for view in (grid, self.totals):
            view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        grid.horizontalHeader().setStretchLastSection(False)
        grid.verticalScrollBar().valueChanged.connect(self.totals.verticalScrollBar().setValue)
        self.totals.verticalScrollBar().valueChanged.connect(grid.verticalScrollBar().setValue)
        grid.verticalHeader().sectionResized.connect(lambda row, old, height: self.totals.setRowHeight(row, height))
        for widget in (grid, grid.viewport(), grid.horizontalHeader(), grid.horizontalScrollBar()):
            widget.installEventFilter(self)
        self.sync_columns()

    def sync_columns(self):
        last = self.grid.columnCount() - 1
        for col in range(self.grid.columnCount()):
            self.grid.setColumnHidden(col, col == last)
            self.totals.setColumnHidden(col, col != last)
        for row in range(self.grid.rowCount()):
            self.totals.setRowHeight(row, self.grid.rowHeight(row))
        self.grid.horizontalHeader().update_height()
        self.sync_geometry()

    def sync_geometry(self):
        self.totals.horizontalHeader().setFixedHeight(self.grid.horizontalHeader().height())
        bar = self.grid.horizontalScrollBar()
        self.bottom_gap.setFixedHeight(bar.height() if bar.isVisible() else 0)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self.sync_geometry()
        return super().eventFilter(watched, event)


def course_query(text):
    query = text.strip().replace("스고", "SUGO").replace("수고", "SUGO")
    return re.sub(r"^(?:어텀|오텀|autumn)(?:\s*(?:링|ring))?", "오텀 링", query, flags=re.IGNORECASE)


class CourseCompleter(QCompleter):
    def splitPath(self, path):
        # QLineEdit also requests completions directly during typing and IME commits.
        return [course_query(path)]


class SearchableComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        completer = CourseCompleter(self.model(), self)
        self.setCompleter(completer)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setMaxVisibleItems(12)
        completer.popup().setObjectName("courseChoices")
        self.lineEdit().installEventFilter(self)
        self.lineEdit().textEdited.connect(self.filter_choices)
        self.arrow = QToolButton(self)
        self.arrow.setArrowType(Qt.ArrowType.DownArrow)
        self.arrow.setToolTip("코스 목록 열기 · 입력한 글자를 포함하는 코스 검색")
        self.arrow.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.arrow.setObjectName("courseArrow")
        self.arrow.clicked.connect(self.showPopup)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrow.setGeometry(self.width() - 26, 2, 24, self.height() - 4)

    def filter_choices(self, value):
        self.completer().setCompletionPrefix(value)
        self.completer().complete()

    def showPopup(self):
        self.lineEdit().setFocus()
        text = self.currentText()
        self.filter_choices("" if self.findText(text, Qt.MatchFlag.MatchExactly) >= 0 else text)

    def eventFilter(self, watched, event):
        if watched is self.lineEdit() and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Tab:
            completer = self.completer()
            if completer.popup().isVisible() and completer.completionCount():
                index = completer.popup().currentIndex()
                text = index.data() if index.isValid() else completer.currentCompletion()
                match = self.findText(text, Qt.MatchFlag.MatchExactly)
                if match >= 0:
                    self.setCurrentIndex(match)
                completer.popup().hide()
        return super().eventFilter(watched, event)


class TrackPicker(QWidget):
    """Choose a catalog layout or keep a round-specific name without an official ID."""
    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.combo = SearchableComboBox()
        self.combo.addItem("코스 미정", None)
        for track in catalog["tracks"]:
            self.combo.addItem(track["name"], track)
        self.combo.lineEdit().setPlaceholderText("코스 이름 검색 · 스고, 어텀, Autumn Ring")
        self.custom = QLineEdit()
        self.custom.setMaxLength(200)
        self.custom.setPlaceholderText("리더보드에 표시할 코스 이름")
        self.custom.setAccessibleName("직접 입력한 코스 이름")
        self.custom.hide()
        self.manual = QCheckBox("직접 입력")
        self.manual.toggled.connect(self.change_mode)
        row.addWidget(self.combo, 1)
        row.addWidget(self.custom, 1)
        row.addWidget(self.manual)
        self.setFocusProxy(self.combo)

    def change_mode(self, manual):
        if manual and not self.custom.text() and self.combo.currentText() != self.combo.itemText(0):
            self.custom.setText(self.combo.currentText())
        self.combo.setVisible(not manual)
        self.custom.setVisible(manual)
        field = self.custom if manual else self.combo
        self.setFocusProxy(field)
        field.setFocus()
        editor = self.custom if manual else self.combo.lineEdit()
        editor.selectAll()

    def restore(self, rnd):
        # Official names can change between catalog revisions.
        index = next((i for i, track in enumerate(self.catalog["tracks"], 1)
                      if track["id"] == rnd.track_id), -1)
        if index < 0 and rnd.track_id:
            index = self.combo.findText(rnd.track_name)
        if index >= 0:
            self.combo.setCurrentIndex(index)
        elif rnd.track_name != "미정":
            self.custom.setText(rnd.track_name)
            self.manual.setChecked(True)

    def make_round(self, name):
        if self.manual.isChecked():
            text = self.custom.text().strip()
            if not text:
                raise ValidationError("코스 이름을 입력하세요.")
            return Round(name, track_name=text)
        text = course_query(self.combo.currentText())
        index = self.combo.findText(text, Qt.MatchFlag.MatchFixedString)
        if index < 0 and text.casefold() == "sugo":
            index = self.combo.findText("SUGO 인터내셔널 레이싱 코스")
        if index < 0:
            raise ValidationError("목록에서 코스를 선택하거나 ‘직접 입력’을 체크하세요.")
        track = self.combo.itemData(index)
        if not track:
            return Round(name)
        return Round(name, track["id"], track["name"], self.catalog["retrieved_at"])
