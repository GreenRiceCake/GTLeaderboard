import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import unittest
from unittest.mock import patch
from test_support import WorkspaceDirectory

from PySide6.QtCore import Qt
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gtleaderboard.catalog import load_catalog
from gtleaderboard.domain import League, Round, add_drivers, standings
from gtleaderboard.storage import load_league
from gtleaderboard.ui import MainWindow, RoundDialog, RulesDialog
from gtleaderboard.application import configure_app
from gtleaderboard.workflow_ui import SeasonWizard


APP = QApplication.instance() or QApplication([])
configure_app(APP)


class UiWorkflowTests(unittest.TestCase):
    def setUp(self):
        league = League("UI 테스트")
        add_drivers(league, ["한글 닉네임", "Early Dawn", "Rocket_Silvia"])
        league.rounds = [Round("R01"), Round("R02")]
        self.window = MainWindow(league)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.dirty = self.window.editor_dirty = False
        self.window.close()
        APP.processEvents()

    def test_manual_entry_dns_edit_and_save(self):
        window = self.window
        window.tabs.setCurrentIndex(1)
        a, b, c = [d.id for d in window.league.drivers]
        window.row_widgets[a][1].setValue(1)
        window.row_widgets[a][2].setChecked(True)
        window.row_widgets[b][1].setValue(2)
        QTest.mouseClick(window.apply_button, Qt.MouseButton.LeftButton)
        rnd = window.league.rounds[0]
        self.assertEqual(rnd.results[c].source, "auto_dns")
        self.assertEqual(standings(window.league)[0]["total"], 28)
        window.row_widgets[a][1].setValue(2)
        window.row_widgets[b][1].setValue(1)
        QTest.mouseClick(window.apply_button, Qt.MouseButton.LeftButton)
        self.assertEqual(standings(window.league)[0]["id"], b)
        self.assertEqual(len(rnd.history), 2)
        self.assertEqual([rev.reason for rev in rnd.history], ["최초 결과 입력", "경기 결과 수정"])
        self.assertFalse(hasattr(window, "reason"))
        with WorkspaceDirectory() as folder:
            window.path = Path(folder) / "저장.png"
            self.assertTrue(window.save())
            self.assertEqual(load_league(window.path), window.league)
            self.assertFalse(window.dirty)

    def test_invalid_positions_show_error_and_preserve_draft(self):
        a, b, _ = list(self.window.row_widgets)
        self.window.row_widgets[a][1].setValue(1)
        self.window.row_widgets[b][1].setValue(1)
        with patch.object(self.window, "error") as error:
            self.assertFalse(self.window.apply_editor())
            error.assert_called_once()
        self.assertTrue(self.window.editor_dirty)
        self.assertFalse(self.window.league.rounds[0].confirmed)

    def test_cancel_round_switch_preserves_editor(self):
        first = self.window.current_round_id
        driver = next(iter(self.window.row_widgets))
        self.window.row_widgets[driver][1].setValue(1)
        with patch.object(self.window, "resolve_editor", return_value=False):
            self.window.round_combo.setCurrentIndex(1)
        self.assertEqual(self.window.current_round_id, first)
        self.assertEqual(self.window.round_combo.currentData(), first)
        self.assertEqual(self.window.row_widgets[driver][1].value(), 1)

    def test_sugo_korean_ime_mouse_tab_and_confirmation(self):
        dialog = RoundDialog("R01", load_catalog())
        self.addCleanup(dialog.close)
        dialog.show()
        APP.processEvents()
        edit = dialog.track.lineEdit()
        completer = dialog.track.completer()
        for query in ("스고", "수고", "sugo", "스고 인터"):
            edit.setFocus()
            edit.selectAll()
            event = QInputMethodEvent()
            event.setCommitString(query)
            APP.sendEvent(edit, event)
            APP.processEvents()
            self.assertEqual(completer.completionCount(), 1)
            self.assertEqual(completer.currentCompletion(), "SUGO 인터내셔널 레이싱 코스")
            popup = completer.popup()
            if query == "스고":
                index = completer.completionModel().index(0, 0)
                QTest.mouseClick(popup.viewport(), Qt.MouseButton.LeftButton, pos=popup.visualRect(index).center())
            elif query == "수고":
                popup.hide()
            else:
                QTest.keyClick(edit, Qt.Key.Key_Tab)
            self.assertEqual(dialog.value().track_id, "4bf61b")
            self.assertEqual(dialog.value().track_name, "SUGO 인터내셔널 레이싱 코스")

    def test_autumn_aliases_match_every_layout_and_keep_official_ids(self):
        catalog = load_catalog()
        layouts = {t["name"]: t["id"] for t in catalog["tracks"] if t["circuit"] == "오텀 링"}
        dialog = RoundDialog("R01", catalog)
        self.addCleanup(dialog.close)
        dialog.show()
        APP.processEvents()
        edit = dialog.track.lineEdit()
        completer = dialog.track.completer()
        for query in ("어텀", "어텀링", "어텀 링", "오텀", "autumn", "AUTUMN", "Autumn Ring"):
            with self.subTest(query=query):
                edit.setFocus()
                edit.selectAll()
                event = QInputMethodEvent()
                event.setCommitString(query)
                APP.sendEvent(edit, event)
                APP.processEvents()
                model = completer.completionModel()
                self.assertEqual({model.index(i, 0).data() for i in range(model.rowCount())}, set(layouts))
                self.assertEqual(dialog.value().track_id, layouts["오텀 링"])
                index = model.index(2, 0)
                name = index.data()
                popup = completer.popup()
                QTest.mouseClick(popup.viewport(), Qt.MouseButton.LeftButton, pos=popup.visualRect(index).center())
                self.assertEqual(dialog.value().track_name, name)
                self.assertEqual(dialog.value().track_id, layouts[name])
        dialog.track.setEditText("Autumn Ring - GP 역주행")
        self.assertEqual(dialog.value().track_id, layouts["오텀 링 - GP 역주행"])
        dialog.picker.manual.click()
        dialog.picker.custom.setText("어텀")
        self.assertEqual(dialog.value().track_name, "어텀")
        self.assertEqual(dialog.value().track_id, "")

    def test_custom_track_in_wizard_and_empty_name_validation(self):
        wizard = SeasonWizard(load_catalog(), self.window)
        self.addCleanup(wizard.close)
        wizard.show()
        wizard.next()
        wizard.next()
        wizard.picker.manual.click()
        wizard.picker.custom.setText("  ")
        with patch("gtleaderboard.workflow_ui.QMessageBox.warning") as warning:
            self.assertFalse(wizard.validateCurrentPage())
            warning.assert_called_once()
        wizard.picker.custom.setText("  스고 단축  ")
        self.assertTrue(wizard.validateCurrentPage())
        rnd = wizard.league.rounds[0]
        self.assertEqual((rnd.track_id, rnd.track_name, rnd.catalog_date), ("", "스고 단축", ""))
        wizard.picker.manual.click()
        wizard.track.setEditText("수고")
        self.assertTrue(wizard.validateCurrentPage())
        self.assertEqual(wizard.league.rounds[0].track_id, "4bf61b")

    def test_custom_round_png_and_edit_back_to_catalog(self):
        def add(dialog):
            dialog.track.setEditText("우리 카페 코스")
            dialog.picker.manual.click()
            self.assertEqual(dialog.picker.custom.text(), "우리 카페 코스")
            dialog.picker.custom.setText("스고")
            return RoundDialog.DialogCode.Accepted

        with patch.object(RoundDialog, "exec", new=add):
            self.window.add_round()
        with WorkspaceDirectory() as folder:
            self.window.path = Path(folder) / "직접입력.png"
            self.assertTrue(self.window.save())
            self.window.league = load_league(self.window.path)
        rnd = self.window.current_round()
        self.assertEqual((rnd.track_name, rnd.track_id, rnd.catalog_date), ("스고", "", ""))

        def edit(dialog):
            self.assertTrue(dialog.picker.manual.isChecked())
            self.assertEqual(dialog.picker.custom.text(), "스고")
            dialog.picker.manual.click()
            dialog.track.setEditText("수고")
            return RoundDialog.DialogCode.Accepted

        with patch.object(RoundDialog, "exec", new=edit):
            self.window.edit_track()
        rnd = self.window.current_round()
        self.assertEqual(rnd.track_id, "4bf61b")
        self.assertEqual(rnd.catalog_date, self.window.catalog["retrieved_at"])

    def test_empty_manual_track_keeps_dialog_open(self):
        dialog = RoundDialog("R01", load_catalog())
        self.addCleanup(dialog.close)
        dialog.show()
        dialog.picker.manual.click()
        dialog.picker.custom.setText("  ")
        with patch("gtleaderboard.ui.QMessageBox.warning") as warning:
            dialog.accept()
            warning.assert_called_once()
        self.assertTrue(dialog.isVisible())

    def test_official_layouts_and_racing_lime_titles(self):
        from gtleaderboard.racing_lime import headline
        catalog = load_catalog()
        tracks = catalog["tracks"]
        self.assertGreaterEqual(len({t["base_id"] for t in tracks}), 43)
        self.assertGreaterEqual(sum(t["circuit"] == "오텀 링" for t in tracks), 10)
        self.assertEqual(len(set(t["name"] for t in tracks)), len(tracks))
        dialog = RoundDialog("R01", catalog)
        for title, name in (("SUGO", "SUGO 인터내셔널 레이싱 코스"),
                            ("AUTUMN RING", "오텀 링 - GP 역주행"),
                            ("SARDEGNA", "사르데냐 - 로드 트랙 - B")):
            dialog.track.setCurrentIndex(dialog.track.findText(name))
            self.assertEqual(dialog.value().track_name, name)
            self.assertEqual(headline(dialog.value()), title)

    def test_old_track_prefills_by_id_without_mutating_a_cancelled_edit(self):
        rnd = self.window.current_round()
        rnd.track_id, rnd.track_name = "2066d9", "뉘르부르크링 - GP"
        def cancel(dialog):
            self.assertEqual(dialog.value().track_id, "2066d9")
            self.assertEqual(dialog.value().track_name, "뉘르부르크링 GP")
            return RoundDialog.DialogCode.Rejected
        with patch.object(RoundDialog, "exec", new=cancel):
            self.window.edit_track()
        self.assertEqual(self.window.current_round().track_name, "뉘르부르크링 - GP")
        with patch.object(RoundDialog, "exec", return_value=RoundDialog.DialogCode.Accepted):
            self.window.edit_track()
        self.assertEqual(self.window.current_round().track_name, "뉘르부르크링 GP")
        self.assertEqual(self.window.current_round().track_id, "2066d9")

    def test_official_track_parser_accepts_both_literal_formats(self):
        from tools.update_tracks import parse_tracks
        source = '{baseId:"abc",countryName:`일본`,id:`def`,nameBase:"오텀 링",nameLong:`오텀 \u200b링`}'
        self.assertEqual(parse_tracks(source)[0]["name"], "오텀 링")
        with self.assertRaises(RuntimeError):
            parse_tracks(source + source)
        with self.assertRaises(RuntimeError):
            parse_tracks(source.replace("nameBase", "missing"))

    def test_dialogs_and_official_catalog(self):
        catalog = load_catalog()
        self.assertGreaterEqual(len(catalog["tracks"]), 132)
        self.assertEqual(len({t["id"] for t in catalog["tracks"]}), len(catalog["tracks"]))
        dialog = RoundDialog("R03", catalog)
        dialog.track.setCurrentIndex(1)
        self.assertEqual(dialog.value().track_id, catalog["tracks"][0]["id"])
        rules = RulesDialog(self.window.league)
        self.assertEqual(rules.values(), self.window.league.rules)


if __name__ == "__main__":
    unittest.main()
