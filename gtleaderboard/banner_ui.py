"""Interactive framing using the same image placement as the PNG renderer."""
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QSlider, QVBoxLayout, QWidget

from .racing_lime import LIME, banner, draw_banner, initial_framing, placement
from .ui import button


class BannerView(QWidget):
    changed = Signal()

    def __init__(self, image, size, framing):
        super().__init__()
        self.image = image
        self.ratio = size[0] / size[1]
        self.framing = framing
        self.drag = None
        self.setMinimumHeight(150)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("배너 구도 미리보기")

    def target(self):
        width = min(self.width() - 4, (self.height() - 4) * self.ratio)
        height = width / self.ratio
        return QRectF((self.width()-width)/2, (self.height()-height)/2, width, height)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            target = self.target()
            painter.fillRect(self.rect(), QColor("#242923"))
            draw_banner(painter, self.image, target, self.framing)
            painter.setPen(QPen(QColor(LIME), 1))
            painter.drawRect(target.adjusted(-1, -1, 1, 1))
        finally:
            painter.end()

    def set_framing(self, framing):
        self.framing = framing
        self.update()
        self.changed.emit()

    def move_photo(self, delta, zoom=None, anchor=None):
        target = self.target()
        old = placement(self.image, target, self.framing)
        framing = replace(self.framing, zoom=zoom or self.framing.zoom)
        new = placement(self.image, target, framing)
        point = anchor if anchor is not None else target.center()
        # Keep the same image point under the pointer while zooming.
        def focus(pos, start, length, center, shift, extent, span):
            value = (pos - start) / length + (center - pos - shift) / extent
            half = min(0.5, span / (2 * extent))
            return max(half, min(1 - half, value))
        x = focus(point.x(), old.x(), old.width(), target.center().x(), delta.x(), new.width(), target.width())
        y = focus(point.y(), old.y(), old.height(), target.center().y(), delta.y(), new.height(), target.height())
        self.set_framing(replace(framing, x=x, y=y))

    def zoom_to(self, value, anchor=None):
        value = max(100, min(400, value))
        if value != self.framing.zoom:
            self.move_photo(QPointF(), value, anchor)

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta and self.target().contains(event.position()):
            self.zoom_to(self.framing.zoom + (5 if delta > 0 else -5), event.position())
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.target().contains(event.position()):
            self.drag = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.move_photo(event.position() - self.drag)
            self.drag = event.position()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = None
            self.setCursor(Qt.OpenHandCursor)

    def keyPressEvent(self, event):
        steps = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        if event.key() in steps:
            self.move_photo(QPointF(*steps[event.key()]) * 4)
        else:
            super().keyPressEvent(event)


class BannerDialog(QDialog):
    def __init__(self, photo, framing, size, parent=None):
        super().__init__(parent)
        self.setWindowTitle("배너 사진 편집")
        self.resize(960, 486)
        self.setMinimumWidth(620)
        self.initial = initial_framing(photo)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("배너에 표시될 영역"), 1)
        heading.addWidget(QLabel(f"{size[0] / size[1]:.2f} : 1"))
        layout.addLayout(heading)
        self.view = BannerView(banner(photo), size, framing or self.initial)
        layout.addWidget(self.view, 1)
        controls = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItems(["배너 채우기", "사진 전체 보기"])
        controls.addWidget(self.mode)
        controls.addWidget(QLabel("확대"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(100, 400)
        self.slider.setAccessibleName("사진 확대 비율")
        controls.addWidget(self.slider, 1)
        self.percent = QLabel()
        self.percent.setMinimumWidth(48)
        controls.addWidget(self.percent)
        controls.addWidget(button("구도 초기화", lambda: self.view.set_framing(self.initial)))
        layout.addLayout(controls)
        hint = QLabel("드래그로 이동하고 휠로 확대·축소하세요. 사진 전체 보기에서는 빈 공간에 어두운 여백이 생깁니다.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        targets = QHBoxLayout()
        targets.addWidget(QLabel("적용 범위"))
        self.scope = QComboBox()
        self.scope.setAccessibleName("배너 적용 범위")
        self.scope.addItem("현재 리더보드에만", "current")
        self.scope.addItem("모든 리더보드", "all")
        self.scope.addItem("모든 라운드에만", "rounds")
        targets.addWidget(self.scope)
        self.scope_hint = QLabel()
        self.scope_hint.setWordWrap(True)
        targets.addWidget(self.scope_hint, 1)
        layout.addLayout(targets)
        self.scope.currentIndexChanged.connect(self.describe_scope)
        self.describe_scope()
        bottom = QHBoxLayout()
        notice = QLabel("편집을 위해 화면 밖 영역을 포함한 사진 사본도 PNG에 저장됩니다." if photo
                        else "기본 사진  ·  스파 프랑코샹")
        notice.setWordWrap(True)
        bottom.addWidget(notice, 1)
        bottom.addWidget(button("취소", self.reject))
        apply = button("적용", self.accept, True)
        apply.setDefault(True)
        bottom.addWidget(apply)
        layout.addLayout(bottom)
        self.view.changed.connect(self.sync)
        self.slider.valueChanged.connect(self.view.zoom_to)
        self.mode.currentIndexChanged.connect(
            lambda index: self.view.set_framing(replace(self.initial, fit=bool(index))))
        self.sync()

    def describe_scope(self):
        self.scope_hint.setText({
            "current": "지금 선택한 표의 사진과 구도만 변경합니다.",
            "all": "종합과 모든 라운드의 사진·구도를 통일합니다. 새 라운드에도 적용됩니다.",
            "rounds": "종합은 유지하고 모든 라운드의 사진·구도를 통일합니다. 새 라운드에도 적용됩니다.",
        }[self.scope.currentData()])

    def accept(self):
        scope = self.scope.currentData()
        if scope != "current":
            board = getattr(self.parent(), "board", None)
            if board is not None:
                affected = [key for key, _ in board.banners if key or scope == "all"]
                if affected or board.round_default is not None:
                    target = "종합과 모든 라운드" if scope == "all" else "종합을 제외한 모든 라운드"
                    answer = QMessageBox.question(
                        self, "배너 일괄 적용",
                        f"{target}의 배너를 이 사진과 구도로 바꿀까요?\n기존 개별 설정을 덮어씁니다.",
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    if answer != QMessageBox.Yes:
                        return
        super().accept()

    def sync(self):
        framing = self.view.framing
        self.slider.blockSignals(True)
        self.slider.setValue(framing.zoom)
        self.slider.blockSignals(False)
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(int(framing.fit))
        self.mode.blockSignals(False)
        self.percent.setText(f"{framing.zoom}%")
