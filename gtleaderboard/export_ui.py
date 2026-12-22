"""Fit-all preview and lossless PNG output of the same frozen season snapshot."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import re

from PySide6.QtCore import Signal, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QMenu, QPushButton, QComboBox, QDialog, QFileDialog, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QMessageBox, QSpinBox, QVBoxLayout

from .export_png import render_sheet, save_png
from .storage import serialize_league
from .ui import button
from .boards import THEMES, Board


class SheetView(QGraphicsView):
    zoom_changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setStyleSheet("background: palette(mid); border: 0;")
        self.zoom_percent = 100
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    @property
    def fitted(self):
        return self.zoom_percent == 100

    def fit_all(self):
        self.set_zoom(100)

    def set_zoom(self, percent):
        self.zoom_percent = max(25, min(800, int(percent)))
        self.apply_zoom()
        self.zoom_changed.emit(self.zoom_percent)

    def apply_zoom(self):
        scene = self.sceneRect()
        if scene.isEmpty():
            return
        available = self.viewport().rect().adjusted(4, 4, -4, -4)
        base = min(available.width() / scene.width(), available.height() / scene.height())
        factor = max(0.0001, base * self.zoom_percent / 100)
        self.setTransform(QTransform.fromScale(factor, factor))
        if self.fitted:
            self.centerOn(scene.center())

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            cursor = event.position().toPoint()
            before = self.mapToScene(cursor)
            self.set_zoom(self.zoom_percent + (max(1, round(abs(delta) / 120 * 25)) * (1 if delta > 0 else -1)))
            if not self.fitted:
                after = self.mapToScene(cursor)
                self.centerOn(self.mapToScene(self.viewport().rect().center()) + before - after)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.apply_zoom()


class ExportDialog(QDialog):
    saved = Signal(str, object, int)

    def __init__(self, league, parent=None, *, suggested_path=None):
        super().__init__(parent)
        self.league = deepcopy(league)
        self.suggested_path = suggested_path
        self.setWindowTitle("리더보드 · PNG 저장")
        self.resize(1180, 860)
        self.setMinimumSize(800, 600)
        layout = QVBoxLayout(self)
        initial = getattr(parent, "board", Board())
        options = QHBoxLayout()
        options.addWidget(QLabel("리더보드"))
        self.scope = QComboBox()
        self.scope.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(12)
        self.scope.addItem("시즌 종합", "")
        for rnd in league.rounds:
            if rnd.confirmed:
                self.scope.addItem(f"{rnd.name} · {rnd.track_name}", rnd.id)
        self.scope.setCurrentIndex(max(0, self.scope.findData(initial.round_id)))
        self.scope.setToolTip("결과를 반영한 라운드의 결승 순위표를 선택할 수 있습니다.")
        options.addWidget(self.scope, 1)
        self.awards_button = QPushButton()
        menu = QMenu(self.awards_button)
        menu.setStyleSheet("QMenu { menu-scrollable: 1; }")
        self.awards_button.setMenu(menu)
        self.show_race = menu.addAction("이 라운드의 폴 · 패랩 표시")
        self.show_race.setCheckable(True)
        self.show_race.triggered.connect(self.change_race_awards)
        menu.addAction("모든 라운드 표시", lambda: self.select_awards(True))
        menu.addAction("모두 숨기기", lambda: self.select_awards(False))
        menu.addSeparator()
        self.awards = {}
        self.all_rounds = initial.awards is None
        for rnd in league.rounds:
            action = menu.addAction(f"{rnd.name} · {rnd.track_name}".replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(initial.shows(rnd))
            action.triggered.connect(self.toggle_awards)
            self.awards[rnd.id] = action
        self.awards_button.setEnabled(bool(self.awards))
        self.awards_button.setToolTip("표에 표시할 기록만 선택합니다. 보너스 점수에는 영향을 주지 않습니다.")
        options.addWidget(self.awards_button)
        options.addWidget(QLabel("이미지 테마"))
        self.theme = QComboBox()
        for key, name in THEMES.items():
            self.theme.addItem(name, key)
        # A new preview follows the app. Quick save keeps the saved board's theme.
        default_theme = getattr(parent, "app_theme", initial.theme)
        self.theme.setCurrentIndex(self.theme.findData(default_theme))
        self.theme.setToolTip("창을 열면 앱 테마가 기본으로 선택됩니다. 여기에서 바꾼 테마는 PNG에만 적용됩니다.")
        options.addWidget(self.theme)
        self.board = initial.for_league(self.league)
        self.photo_button = QPushButton("배너 사진")
        photo_menu = QMenu(self.photo_button)
        photo_menu.addAction("현재 사진 편집…", self.edit_photo)
        photo_menu.addAction("사진 선택…", self.choose_photo)
        photo_menu.addSeparator()
        self.use_common = photo_menu.addAction("공통 배너 사용", self.restore_common_banner)
        self.reset_banner = photo_menu.addAction("이 표만 기본 사진과 구도로 복원", lambda: self.update_photo(""))
        self.photo_button.setMenu(photo_menu)
        self.photo_button.setToolTip("사진과 구도를 편집한 후 현재 표, 모든 표 또는 모든 라운드에 적용하세요.")
        options.addWidget(self.photo_button)
        layout.addLayout(options)
        bar = QHBoxLayout()
        self.info = QLabel()
        self.info.setWordWrap(True)
        bar.addWidget(self.info, 1)
        self.scale = QComboBox()
        self.scale.addItem("기본 해상도", 1)
        self.scale.addItem("고해상도 · 2배", 2)
        bar.addWidget(self.scale)
        self.view = SheetView()
        bar.addWidget(QLabel("전체 보기 기준"))
        self.zoom = QSpinBox()
        self.zoom.setRange(25, 800)
        self.zoom.setSingleStep(25)
        self.zoom.setSuffix("%")
        self.zoom.setValue(100)
        self.zoom.valueChanged.connect(self.view.set_zoom)
        self.view.zoom_changed.connect(self.sync_zoom)
        bar.addWidget(self.zoom)
        bar.addWidget(button("전체 보기 · 100%", self.view.fit_all))
        layout.addLayout(bar)
        layout.addWidget(self.view, 1)
        hint = QLabel("전체 보기 = 100% · 마우스 휠로 확대·축소, 드래그로 이동합니다. 미리보기 배율은 PNG 저장 해상도에 영향을 주지 않습니다.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        bottom = QHBoxLayout()
        self.data_hint = QLabel()
        self.data_hint.setWordWrap(True)
        bottom.addWidget(self.data_hint, 1)
        self.saved_path = None
        self.open_saved = button('저장 폴더 열기', self.open_saved_folder)
        self.open_saved.setEnabled(False)
        bottom.addWidget(self.open_saved)
        bottom.addWidget(button("닫기", self.reject))
        bottom.addWidget(button("PNG 저장", self.save, True))
        layout.addLayout(bottom)
        self.regenerate()
        self.scale.currentIndexChanged.connect(self.refresh_preview)
        self.scope.currentIndexChanged.connect(self.refresh_preview)
        self.theme.currentIndexChanged.connect(self.refresh_preview)

    def choose_photo(self):
        from .racing_lime import photo_data
        path, _ = QFileDialog.getOpenFileName(self, "배너 사진 선택", "", "배너 사진 (*.jpg *.jpeg *.png)")
        if path:
            try:
                self.show_editor(photo_data(path), None)
            except ValueError as exc:
                QMessageBox.warning(self, "배너 확인", str(exc))

    def edit_photo(self):
        self.show_editor(self.board.photo, self.board.framing)

    def show_editor(self, photo, framing):
        from .banner_ui import BannerDialog
        from .racing_lime import banner_size
        size = banner_size(self.image.width() // self.rendered_scale)
        dialog = BannerDialog(photo, framing, size, self)
        dialog.setWindowTitle(f"배너 사진 편집 · {self.scope.currentText()}")
        try:
            if dialog.exec() == QDialog.Accepted:
                self.update_photo(photo, dialog.view.framing, dialog.scope.currentData())
        finally:
            dialog.deleteLater()

    def restore_common_banner(self):
        self.refresh_preview(candidate=self.board.use_common_banner())

    def update_photo(self, photo, framing=None, scope="current"):
        candidate = self.board.with_banner(photo, framing, scope)
        if self.refresh_preview(candidate=candidate) and scope != "current":
            note = "종합과 모든 라운드" if scope == "all" else "종합을 제외한 모든 라운드"
            self.data_hint.setText(f"{note}에 적용했습니다. 새 라운드에도 적용됩니다. PNG를 저장해 주세요."
                                   + (" 사진의 잘린 부분도 저장됩니다." if photo else ""))

    def select_awards(self, enabled):
        for action in self.awards.values():
            action.setChecked(enabled)
        self.all_rounds = enabled
        self.refresh_preview()

    def change_race_awards(self, checked):
        self.awards[self.scope.currentData()].setChecked(checked)
        self.toggle_awards()

    def toggle_awards(self):
        self.all_rounds = False
        self.refresh_preview()

    def open_saved_folder(self):
        if self.saved_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved_path.resolve().parent)))

    def sync_zoom(self, percent):
        self.zoom.blockSignals(True)
        self.zoom.setValue(percent)
        self.zoom.blockSignals(False)

    def regenerate(self, candidate=None):
        document = serialize_league(self.league)
        selected = frozenset(key for key, action in self.awards.items() if action.isChecked())
        board = replace(candidate or self.board, round_id=self.scope.currentData(),
                        awards=None if self.all_rounds else selected, theme=self.theme.currentData())
        image = render_sheet(self.league, self.scale.currentData(), board)
        self.photo_button.setVisible(board.theme == "lime")
        self.board = board
        self.rendered_scale = self.scale.currentData()
        self.race = board.selected(self.league)
        self.photo_button.setText("라운드 배너" if self.race else "종합 배너")
        self.reset_banner.setEnabled(bool(board.photo or board.framing))
        self.use_common.setVisible(bool(board.round_id) and board.round_default is not None)
        self.use_common.setEnabled(not board.inherits_banner)
        if (board.round_default and board.round_default.photo) or any(entry.photo for _, entry in board.banners):
            self.data_hint.setText("PNG에는 시즌 전체와 모든 표의 배너 사진 사본이 저장됩니다. 잘린 부분도 포함됩니다.")
        elif board.theme == "lime" or board.banners or board.round_default:
            self.data_hint.setText("배너 편집에서 현재 표, 모든 리더보드 또는 모든 라운드를 선택하세요. PNG에 모든 구도가 함께 저장됩니다.")
        else:
            self.data_hint.setText("PNG에는 시즌 전체의 편집 데이터가 저장됩니다. 폴 · 패랩 표시 여부는 점수와 무관합니다.")
        self.show_race.setVisible(bool(self.race))
        for action in self.awards_button.menu().actions()[1:]:
            action.setVisible(not self.race)
        if self.race:
            self.show_race.setChecked(board.shows(self.race))
            label = "표시" if board.shows(self.race) else "숨김"
        else:
            label = "전체" if self.all_rounds else f"{len(selected)}개 라운드" if selected else "숨김"
        self.awards_button.setText(f"폴 · 패랩  {label}")
        self.league_document = document
        self.image = image
        self.view.scene().clear()
        item = self.view.scene().addPixmap(QPixmap.fromImage(image))
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.view.setSceneRect(0, 0, image.width(), image.height())
        self.view.fit_all()
        desc = f"결승 순위 · {len(self.race.roster)}명" if self.race else f"종합 · {len(self.league.drivers)}명 · {len(self.league.rounds)}라운드"
        if board.theme == "lime":
            if board.inherits_banner:
                desc += "  ·  공통 배너"
            elif board.round_id and board.round_default is not None:
                desc += "  ·  개별 배너"
            else:
                desc += "  ·  " + ("선택한 사진" if board.photo else "기본 사진")
            if board.framing:
                desc += f" {board.framing.zoom}%"
        self.info.setText(f"{desc}  |  {image.width()} × {image.height()} px")

    def refresh_preview(self, *, candidate=None):
        try:
            self.regenerate(candidate)
            return True
        except (ValueError, MemoryError) as exc:
            for combo, value in ((self.scale, self.rendered_scale), (self.theme, self.board.theme), (self.scope, self.board.round_id)):
                combo.blockSignals(True)
                combo.setCurrentIndex(combo.findData(value))
                combo.blockSignals(False)
            self.all_rounds = self.board.awards is None
            for rnd in self.league.rounds:
                self.awards[rnd.id].setChecked(self.board.shows(rnd))
            QMessageBox.warning(self, "이미지 크기 확인", str(exc))

    def save(self):
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", self.league.name).strip(" .")[:100] or "리그"
        suggestion = Path(self.suggested_path or f"{name}_종합.png")
        if self.race:
            label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", self.race.name)
            suggestion = suggestion.with_name(f"{name}_{label}.png")
        elif getattr(self.parent(), "board", Board()).round_id:
            suggestion = suggestion.with_name(f"{name}_종합.png")
        path, _ = QFileDialog.getSaveFileName(self, "리더보드 PNG 저장", str(suggestion), "PNG 이미지 (*.png)")
        if not path:
            return
        original = Path(path)
        target = original if original.suffix.lower() == ".png" else original.with_suffix(".png")
        if target != original and target.exists():
            answer = QMessageBox.question(self, "파일 덮어쓰기", f"이미 존재하는 파일입니다. 덮어쓸까요?\n{target}", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        path = str(target)
        try:
            save_png(path, self.image, self.league_document, settings=self.board.settings(self.rendered_scale))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "저장 실패", str(exc))
            return
        self.saved.emit(path, self.league_document, self.scale.currentData())
        self.saved_path = target
        self.open_saved.setEnabled(True)
        QMessageBox.information(self, "PNG 저장 완료", f"시즌 전체 데이터가 포함된 리더보드를 저장했습니다.\n{path}")
