import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox
from gtleaderboard.application import configure_app
from gtleaderboard.domain import League, Round, Result, add_drivers, apply_results, remove_driver, validate_league, standings
from gtleaderboard.ui import MainWindow
from gtleaderboard.export_png import render_sheet, measure_sheet
from gtleaderboard.export_csv import visible_rows
from gtleaderboard.sheet_content import rank_display
from gtleaderboard.storage import serialize_league, load_league, save_league
from test_support import WorkspaceDirectory

APP = QApplication.instance() or QApplication([])
configure_app(APP)

class Version120Tests(unittest.TestCase):
    def make_league(self, count=2):
        league = League('1.2.0 시즌 테스트')
        add_drivers(league, [f'Driver {i + 1}' for i in range(count)])
        league.rounds = [Round('R01'), Round('R02')]
        return league

    def test_delete_history_roundtrip_undo_and_cancel(self):
        league = self.make_league()
        a,b = [d.id for d in league.drivers]
        apply_results(league, league.rounds[0].id, {a:Result('FINISHED',1),b:Result('FINISHED',2)})
        original = deepcopy(league)
        window = MainWindow(league)
        try:
            window.drivers_table.selectRow(0)
            with patch('gtleaderboard.ui.QMessageBox.question', return_value=QMessageBox.No):
                window.delete_driver()
            self.assertEqual(window.league, original)
            with patch('gtleaderboard.ui.QMessageBox.question', return_value=QMessageBox.Yes):
                window.delete_driver()
            validate_league(window.league)
            self.assertNotIn(a, window.league.rounds[0].history[0].results)
            self.assertEqual(window.league.rounds[0].results[b].position, 2)
            with WorkspaceDirectory() as directory:
                path = Path(directory) / 'deleted.gtlb'
                save_league(path, window.league)
                self.assertEqual(load_league(path), window.league)
            window.undo_work(True)
            self.assertEqual(window.league, original)
            window.undo_work(False)
            self.assertEqual(len(window.league.drivers),1)
            remove_driver(window.league,b)
            validate_league(window.league)
            self.assertFalse(window.league.rounds[0].confirmed)
        finally:
            window.dirty = window.editor_dirty = False
            window.close()

    def test_bottom_add_preserves_uncommitted_input(self):
        window = MainWindow(self.make_league(25))
        try:
            window.show(); window.tabs.setCurrentIndex(1); APP.processEvents()
            first = window.league.drivers[0].id
            window.row_widgets[first][1].setValue(1)
            window.results_table.scrollToBottom(); APP.processEvents()
            self.assertTrue(window.round_add_driver_button.isVisible())
            self.assertGreater(window.results_table.verticalScrollBar().value(),0)
            with patch('gtleaderboard.ui.QInputDialog.getMultiLineText',return_value=('New driver', True)):
                window.round_add_driver_button.click()
            self.assertEqual(len(window.row_widgets),26)
            self.assertEqual(window.row_widgets[first][1].value(),1)
            self.assertTrue(window.editor_dirty)
            self.assertFalse(window.current_round().confirmed)
            window.results_table.selectRow(26)
            window.recalculate_selected_weight()
        finally:
            window.dirty = window.editor_dirty = False
            window.close()

    def test_wheel_scrolls_table_without_changing_focused_inputs(self):
        league = self.make_league(25)
        league.rules.weight.enabled=True
        window=MainWindow(league)
        try:
            window.show();window.tabs.setCurrentIndex(1); APP.processEvents()
            key=league.drivers[0].id
            fields=[window.row_widgets[key][0], window.row_widgets[key][1], window.row_widgets[key][4], window.weight_widgets[key].actual]
            for field in fields:
                window.results_table.scrollToTop()
                field.setFocus(); APP.processEvents()
                before = field.currentIndex() if hasattr(field,'currentIndex') else field.value()
                pos=QPointF(field.rect().center())
                event=QWheelEvent(pos,QPointF(field.mapToGlobal(field.rect().center())),QPoint(),QPoint(0,-120),Qt.NoButton,Qt.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
                QApplication.sendEvent(field,event)
                after = field.currentIndex() if hasattr(field,'currentIndex') else field.value()
                self.assertEqual(before,after)
                self.assertGreater(window.results_table.verticalScrollBar().value(),0)
        finally:
            window.dirty=window.editor_dirty=False
            window.close()

    def test_champion_only_when_all_rounds_confirmed_and_ties(self):
        league=self.make_league()
        a,b=[d.id for d in league.drivers]
        self.assertEqual(rank_display(league,standings(league)[0]),'—')
        apply_results(league,league.rounds[0].id,{a:Result('FINISHED',1),b:Result('FINISHED',2)})
        self.assertEqual(rank_display(league,standings(league)[0]),1)
        apply_results(league,league.rounds[1].id,{a:Result('FINISHED',2),b:Result('FINISHED',1)})
        self.assertEqual([rank_display(league,row) for row in standings(league)],['C','C'])
        self.assertEqual([row[0] for row in visible_rows(league)[6:8]],['C','C'])
        layout=measure_sheet(league); image=render_sheet(league,1)
        y=layout.title_height+layout.header_height
        self.assertEqual(image.pixelColor(100,y+2).name(),'#fff4d6')
        self.assertEqual(image.pixelColor(layout.width-40,y+2).name(),'#f5e4b5')
        folder=Path('artifacts/v120');folder.mkdir(parents=True,exist_ok=True)
        image.save(str(folder/'champions.png'))
        league.rounds.append(Round('R03'))
        self.assertEqual(rank_display(league,standings(league)[0]),1)
        empty=self.make_league();empty.rounds=[]
        self.assertEqual(rank_display(empty,standings(empty)[0]),'—')
