from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog
from test_ui import APP
from test_support import WorkspaceDirectory
from gtleaderboard.boards import Board, Framing, race_table
from gtleaderboard.domain import League, Round, Result, add_drivers, apply_results, standings
from gtleaderboard.export_csv import visible_rows
from gtleaderboard.export_png import render_sheet
from gtleaderboard.export_ui import ExportDialog
from gtleaderboard.storage import load_league
from gtleaderboard.ui import MainWindow


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.league = league = League("테스트 리그")
        add_drivers(league, ["First", "Second", "Third"])
        self.r1, self.r2, self.r3 = league.rounds = [Round("R01"), Round("R02"), Round("R03")]
        league.rules.pole.enabled = league.rules.fastest.enabled = False
        a, b, c = league.drivers
        for rnd in league.rounds[:2]:
            apply_results(league, rnd.id, {a.id: Result("FINISHED", 1, penalty=10, note="심사"),
                                          b.id: Result("FINISHED", 2, pole=True, fastest=True, best_lap_ms=135371)})
        self.window = MainWindow(league)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.window.dirty = self.window.editor_dirty = False
        self.window.close()

    def test_selected_awards_without_bonuses_or_ranking_changes(self):
        original = deepcopy(self.league)
        board = Board(awards=frozenset([self.r1.id]))
        self.assertEqual(visible_rows(self.league, board)[6][2:4], ["18 · 폴 · 패랩", 18])
        self.assertEqual(standings(self.league)[0]["total"], 36)
        self.assertEqual(self.league, original)
        self.league.rounds.reverse()
        self.assertEqual(visible_rows(self.league, board)[6][2:5], ["", 18, "18 · 폴 · 패랩"])
        self.league.rules.fastest.enabled = True
        self.assertEqual(visible_rows(self.league, board)[6][3], 21)

    def test_race_keeps_finish_order_when_points_reverse(self):
        headers, rows = race_table(self.league, self.r1, Board(self.r1.id))
        self.assertEqual([r[1] for r in rows], ["First", "Second", "Third"])
        self.assertEqual([r[-1] for r in rows], [15, 18, 0])
        self.assertEqual(rows[1][3:6], ["2'15.371", "폴", "패랩"])
        self.assertEqual(rows[-1][2], "DNS")
        self.assertNotIn("예선 폴", race_table(self.league, self.r1, Board(self.r1.id, frozenset()))[0])

    def test_race_png_roundtrip_and_quick_save(self):
        with WorkspaceDirectory() as directory:
            path = Path(directory) / "race.png"
            def choose(dialog):
                self.assertEqual(dialog.scope.count(), 3)
                dialog.scope.setCurrentIndex(2)
                dialog.theme.setCurrentIndex(1)
                dialog.show_race.trigger()
                self.assertFalse(dialog.board.shows(self.r2))
                dialog.save()
                return QDialog.Rejected
            with patch.object(ExportDialog, "exec", new=choose), patch("gtleaderboard.export_ui.QFileDialog.getSaveFileName", return_value=(str(path), "")), patch("gtleaderboard.export_ui.QMessageBox.information"):
                self.assertTrue(self.window.save_as())
            self.assertEqual(load_league(path), self.league)
            self.window.new_league()
            self.assertTrue(self.window.load_path(path))
            self.assertEqual(self.window.board, Board(self.r2.id, frozenset([self.r1.id,self.r3.id]), "dark"))
            self.assertEqual(self.window.current_round_id, self.r2.id)
            self.window.league.name = "수정"
            self.assertTrue(self.window.save())
            self.assertEqual(QImage(str(path)), render_sheet(self.window.league, 1, self.window.board))
            self.assertEqual(len(load_league(path).rounds), 3)

    def test_jpeg_open_routes_to_review_and_does_not_replace_project(self):
        self.window.dirty = True
        for paths in (["경기.JPG"], ["경기.jpg", "경기2.JPEG"]):
            with patch("gtleaderboard.ui.QFileDialog.getOpenFileNames", return_value=(paths, "")), patch("gtleaderboard.ocr_ui.OcrDialog.start_recognition") as start, patch("gtleaderboard.ocr_ui.OcrDialog.exec", return_value=QDialog.Rejected):
                self.window.open_league()
                start.assert_called_once_with(paths)
        self.assertTrue(self.window.dirty)
        self.assertIs(self.window.league, self.league)

    def test_preview_follows_persisted_app_theme_even_after_custom_png(self):
        with WorkspaceDirectory() as directory:
            settings = QSettings(str(Path(directory) / "settings.ini"), QSettings.IniFormat)
            settings.setValue("appearance/theme", "dark")
            self.window.enable_session(settings, Path(directory))
            target = Path(directory) / "custom.png"
            def choose(dialog):
                self.assertEqual(dialog.theme.currentData(), "dark")
                self.assertEqual(dialog.board.theme, "dark")
                dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
                dialog.scope.setCurrentIndex(1)
                dialog.update_photo("", Framing(zoom=145), "all")
                dialog.save()
                return QDialog.Accepted
            with patch.object(ExportDialog, "exec", new=choose), patch("gtleaderboard.export_ui.QFileDialog.getSaveFileName", return_value=(str(target), "")), patch("gtleaderboard.export_ui.QMessageBox.information"):
                self.assertTrue(self.window.save_as())
            self.assertEqual(self.window.app_theme, "dark")
            self.assertEqual(settings.value("appearance/theme"), "dark")
            self.assertTrue(self.window.load_path(target))
            self.assertEqual(self.window.board.theme, "lime")
            for key in ("dark", "light", "lime"):
                self.window.set_theme(key)
                dialog = ExportDialog(self.window.league, self.window)
                self.assertEqual(dialog.theme.currentData(), key)
                self.assertEqual(dialog.board.theme, key)
                self.assertEqual(dialog.board.round_id, self.r1.id)
                self.assertEqual(dialog.board.framing.zoom, 145)
                self.assertEqual(dialog.photo_button.isHidden(), key != "lime")
                dialog.reject()
            self.window.set_theme("light")
            self.assertTrue(self.window.save())
            self.assertTrue(self.window.load_path(target))
            self.assertEqual(self.window.board.theme, "lime")
            self.assertEqual(self.window.app_theme, "light")
            self.window.close()

    def test_popup_contrast_and_theme_saved_without_losing_draft(self):
        with WorkspaceDirectory() as directory:
            settings = QSettings(str(Path(directory) / "settings.ini"), QSettings.IniFormat)
            self.window.session_settings = settings
            self.window.show()
            self.window.tabs.setCurrentIndex(1)
            combo, position, *_ = next(iter(self.window.row_widgets.values()))
            position.setValue(3)
            for key in ("dark", "lime", "light"):
                self.window.set_theme(key)
                combo.showPopup()
                APP.processEvents()
                palette = combo.view().palette()
                self.assertGreater(abs(palette.base().color().lightness() - palette.text().color().lightness()), 110)
                self.assertEqual(position.value(), 3)
                self.assertEqual(settings.value("appearance/theme"), key)
                combo.hidePopup()
            settings.sync()


    def test_banner_editor_and_export_use_same_geometry(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest
        from gtleaderboard.banner_ui import BannerDialog
        from gtleaderboard.racing_lime import banner_size, placement
        editor = BannerDialog("", None, banner_size(1280), self.window)
        self.addCleanup(editor.close)
        editor.show()
        APP.processEvents()
        view = editor.view
        target = view.target()
        self.assertAlmostEqual(target.width()/target.height(), 1280/273)
        editor.slider.setValue(180)
        origin = target.center().toPoint()
        QTest.mousePress(view, Qt.LeftButton, pos=origin)
        QTest.mouseMove(view, origin + QPoint(70, -40))
        QTest.mouseRelease(view, Qt.LeftButton, pos=origin + QPoint(70, -40))
        self.assertLess(view.framing.x, 0.5)
        self.assertGreater(view.framing.y, 0.53)
        view.move_photo(QPointF(10000, 10000))
        rect = placement(view.image, target, view.framing)
        self.assertAlmostEqual(rect.left(), target.left())
        self.assertAlmostEqual(rect.top(), target.top())
        editor.mode.setCurrentIndex(1)
        self.assertEqual(view.framing.zoom, 100)
        rect = placement(view.image, target, view.framing)
        self.assertAlmostEqual(rect.height(), target.height())
        self.assertLess(rect.width(), target.width())
        self.assertAlmostEqual(rect.width()/rect.height(), 16/9)

    def test_banner_cancel_apply_reset_and_invalid_settings(self):
        dialog = ExportDialog(self.league, self.window)
        self.addCleanup(dialog.close)
        dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
        original = dialog.image
        def adjust(editor):
            editor.slider.setValue(185)
            return QDialog.Accepted
        with patch("gtleaderboard.banner_ui.BannerDialog.exec", new=adjust):
            dialog.edit_photo()
        changed = dialog.image
        self.assertNotEqual(changed, original)
        self.assertEqual(dialog.board.framing.zoom, 185)
        with patch("gtleaderboard.banner_ui.BannerDialog.exec", return_value=QDialog.Rejected):
            dialog.edit_photo()
        self.assertEqual(changed, dialog.image)
        settings = dialog.board.settings(2)
        self.assertEqual(Board.restore(settings), (dialog.board, 2))
        settings["banners"][""]["framing"]["x"] = float("nan")
        self.assertIsNone(Board.restore(settings)[0].framing)
        dialog.update_photo("")
        self.assertEqual(dialog.image, original)

    def test_independent_banners_across_switch_save_reorder_and_reset(self):
        from gtleaderboard.png_data import BANNER_CHUNK, chunks
        from gtleaderboard.racing_lime import photo_data
        with WorkspaceDirectory() as directory:
            target = Path(directory) / "banners.png"
            photos = []
            for color in (0xff882255, 0xff1166aa):
                image = QImage(900, 400, QImage.Format_RGB32)
                image.fill(color)
                photo = Path(directory) / "배너.jpg"
                image.save(str(photo))
                photos.append(photo_data(photo))
            def choose(dialog):
                dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
                dialog.update_photo(photos[0], Framing(zoom=155))
                dialog.scope.setCurrentIndex(1)
                self.assertEqual(dialog.board.photo, "")
                dialog.update_photo(photos[1], Framing(zoom=215))
                dialog.scope.setCurrentIndex(2)
                self.assertIsNone(dialog.board.framing)
                dialog.update_photo(photos[1], Framing(zoom=125))
                dialog.theme.setCurrentIndex(0)
                dialog.scope.setCurrentIndex(0)
                dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
                self.assertEqual(dialog.board.framing.zoom, 155)
                self.assertEqual(dialog.board.photo, photos[0])
                dialog.save()
                return QDialog.Accepted
            with patch.object(ExportDialog, "exec", new=choose), patch("gtleaderboard.export_ui.QFileDialog.getSaveFileName", return_value=(str(target), "")), patch("gtleaderboard.export_ui.QMessageBox.information"):
                self.assertTrue(self.window.save_as())
            self.assertEqual(sum(k == BANNER_CHUNK for k, *_ in chunks(target.read_bytes())), 2)
            self.assertTrue(self.window.load_path(target))
            self.window.league.rounds.reverse()
            self.assertTrue(self.window.save())
            self.assertTrue(self.window.load_path(target))
            dialog = ExportDialog(self.window.league, self.window)
            self.addCleanup(dialog.close)
            self.assertEqual(dialog.board.framing.zoom, 155)
            dialog.scope.setCurrentIndex(1)
            self.assertEqual(dialog.board.round_id, self.r2.id)
            self.assertEqual(dialog.board.framing.zoom, 125)
            dialog.reset_banner.trigger()
            self.assertFalse(dialog.board.photo)
            self.assertIsNone(dialog.board.framing)
            dialog.scope.setCurrentIndex(2)
            self.assertEqual(dialog.board.photo, photos[1])
            self.assertEqual(dialog.board.framing.zoom, 215)
            dialog.scope.setCurrentIndex(0)
            self.assertEqual(dialog.board.photo, photos[0])
            self.assertEqual(dialog.board.framing.zoom, 155)

    def test_old_photo_stays_on_its_original_board_and_deleted_round_is_omitted(self):
        from dataclasses import replace, asdict
        old = {"theme": "lime", "round_id": self.r1.id, "scale": 2,
               "framing": asdict(Framing(zoom=140)), "photo": "YWJj"}
        board, scale = Board.restore(old)
        self.assertEqual(scale, 2)
        self.assertEqual(board.photo, "YWJj")
        self.assertEqual(board.framing.zoom, 140)
        season = replace(board, round_id="")
        self.assertFalse(season.photo)
        self.assertIsNone(season.framing)
        season = season.with_banner("", Framing(zoom=123))
        self.league.rounds.pop(0)
        self.assertEqual(season.for_league(self.league).settings(1)["photos"], [])
        self.assertEqual(season.for_league(self.league).framing.zoom, 123)

    def test_large_banner_collection_survives_png_reembedding(self):
        from base64 import b64encode
        from dataclasses import replace
        from gtleaderboard.png_data import embed_document, read_png_document, chunks, BANNER_CHUNK
        from gtleaderboard.storage import serialize_league
        from gtleaderboard.export_png import save_png
        from gtleaderboard.domain import ValidationError
        board = Board(theme="lime").with_banner(b64encode(b"a" * 2400000).decode())
        board = replace(board, round_id=self.r1.id).with_banner(b64encode(b"b" * 2400000).decode())
        with WorkspaceDirectory() as directory:
            target = Path(directory) / "many.png"
            image = QImage(10, 10, QImage.Format_RGB32)
            image.fill(0)
            document = serialize_league(self.league)
            save_png(target, image, document, settings=board.settings(1))
            data = embed_document(target.read_bytes(), document, settings=board.settings(1))
            target.write_bytes(data)
            self.assertEqual(Board.restore(read_png_document(target, with_settings=True)[1])[0], board)
            self.assertEqual(QImage(str(target)), image)
            _, _, start, end = next(item for item in chunks(data) if item[0] == BANNER_CHUNK)
            target.write_bytes(data[:start] + data[end:])
            with self.assertRaises(ValidationError):
                read_png_document(target, with_settings=True)

    def test_common_banners_roundtrip_with_new_round_and_override(self):
        from dataclasses import replace
        from gtleaderboard.export_png import save_png
        from gtleaderboard.png_data import read_png_document, BANNER_CHUNK, chunks
        from gtleaderboard.racing_lime import photo_data
        from gtleaderboard.storage import serialize_league
        with WorkspaceDirectory() as directory:
            photo = Path(directory) / "shared.jpg"
            image = QImage(900, 400, QImage.Format_RGB32)
            image.fill(0xff1166aa)
            image.save(str(photo))
            encoded = photo_data(photo)
            framing = Framing(0.45, 0.6, 155)
            season = Board(theme="lime").with_banner(encoded, framing, "all")
            r1 = replace(season, round_id=self.r1.id)
            self.assertTrue(r1.inherits_banner)
            self.assertEqual(season.current_banner, r1.current_banner)
            r1 = r1.with_banner("")
            self.assertFalse(r1.inherits_banner)
            self.assertFalse(r1.photo)
            target = Path(directory) / "shared.png"
            save_png(target, render_sheet(self.league, 1, r1), serialize_league(self.league), settings=r1.settings(1))
            self.assertEqual(sum(k == BANNER_CHUNK for k,*_ in chunks(target.read_bytes())), 1)
            self.assertTrue(self.window.load_path(target))
            self.assertEqual(self.window.board, r1)
            new = Round("R04")
            self.window.league.rounds.append(new)
            apply_results(self.window.league, new.id, {self.league.drivers[0].id: Result("FINISHED", 1)})
            self.assertTrue(self.window.save())
            board, _ = Board.restore(read_png_document(target, with_settings=True)[1])
            self.assertEqual(replace(board, round_id=new.id).current_banner, season.current_banner)
            self.assertEqual(board.use_common_banner(), replace(season, round_id=self.r1.id))
            rounds = board.with_banner("", Framing(zoom=180), "rounds")
            self.assertEqual(replace(rounds, round_id="").current_banner, season.current_banner)
            self.assertTrue(rounds.inherits_banner)
            self.assertEqual(replace(rounds, round_id=new.id).framing.zoom, 180)
            self.assertEqual(rounds.with_banner(encoded, framing, "all"), replace(season, round_id=self.r1.id))

    def test_banner_scope_editor_confirmation_and_return_to_common(self):
        from gtleaderboard.banner_ui import BannerDialog
        from PySide6.QtWidgets import QMessageBox
        dialog = ExportDialog(self.league, self.window)
        self.addCleanup(dialog.close)
        dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
        dialog.update_photo("", Framing(zoom=155))
        dialog.scope.setCurrentIndex(1)
        dialog.update_photo("", Framing(zoom=140))
        def choose(editor):
            self.assertEqual(editor.scope.currentData(), "current")
            editor.scope.setCurrentIndex(editor.scope.findData("rounds"))
            editor.slider.setValue(210)
            editor.accept()
            return editor.result()
        with patch.object(BannerDialog, "exec", new=choose), patch.object(QMessageBox, "question", return_value=QMessageBox.No) as confirm:
            dialog.edit_photo()
            confirm.assert_called_once()
            self.assertEqual(dialog.board.framing.zoom, 140)
            self.assertIsNone(dialog.board.round_default)
            confirm.return_value = QMessageBox.Yes
            dialog.edit_photo()
        self.assertEqual(dialog.board.framing.zoom, 210)
        dialog.scope.setCurrentIndex(0)
        self.assertEqual(dialog.board.framing.zoom, 155)
        dialog.scope.setCurrentIndex(2)
        self.assertEqual(dialog.board.framing.zoom, 210)
        dialog.reset_banner.trigger()
        self.assertIsNone(dialog.board.framing)
        self.assertTrue(dialog.use_common.isEnabled())
        dialog.use_common.trigger()
        self.assertTrue(dialog.board.inherits_banner)
        self.assertEqual(dialog.board.framing.zoom, 210)
        self.assertFalse(dialog.use_common.isEnabled())

    def test_lime_custom_banner_survives_reopening_without_original(self):
        from gtleaderboard.racing_lime import banner
        with WorkspaceDirectory() as directory:
            photo = Path(directory) / "배너.png"
            pic = QImage(1200, 600, QImage.Format_RGB32)
            pic.fill(0xff883344)
            pic.save(str(photo))
            target = Path(directory) / "saved.png"
            def choose(dialog):
                dialog.scope.setCurrentIndex(1)
                dialog.theme.setCurrentIndex(dialog.theme.findData("lime"))
                dialog.scale.setCurrentIndex(1)
                with patch("gtleaderboard.export_ui.QFileDialog.getOpenFileName", return_value=(str(photo), "")):
                    with patch("gtleaderboard.banner_ui.BannerDialog.exec", return_value=QDialog.Accepted):
                        dialog.choose_photo()
                self.assertTrue(dialog.board.photo)
                self.assertEqual(banner(dialog.board.photo).height(), 600)
                dialog.update_photo(dialog.board.photo, Framing(0.4, 0.6, 180))
                dialog.save()
                return QDialog.Accepted
            with patch.object(ExportDialog, "exec", new=choose), patch("gtleaderboard.export_ui.QFileDialog.getSaveFileName", return_value=(str(target), "")), patch("gtleaderboard.export_ui.QMessageBox.information"):
                self.assertTrue(self.window.save_as())
            photo.unlink()
            banner.cache_clear()
            before = QImage(str(target))
            self.assertTrue(self.window.load_path(target))
            self.assertEqual(self.window.board.theme, "lime")
            self.assertEqual(self.window.board.framing, Framing(0.4, 0.6, 180))
            self.assertTrue(self.window.save())
            self.assertEqual(QImage(str(target)), before)
            self.assertEqual(load_league(target), self.league)
