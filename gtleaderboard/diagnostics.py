"""Explicit developer self-test used to validate the packaged executable."""
import json
from pathlib import Path
import sys
import traceback
from uuid import uuid4


def self_test(app, report_path, screenshots=()):
    from . import __version__
    from .catalog import load_catalog, model_directory
    from .domain import League, Round, Result, WeightRules, WeightRecord, add_drivers, apply_results, standings
    from .export_png import render_sheet, save_png
    from .storage import save_league, load_league, serialize_league
    from .ocr import TextRecognizer, recognize_screenshot
    from .export_csv import save_csv
    from .ui import MainWindow
    from .update_ui import UpdateDialog
    from .online_updates import default_manifest_url
    path = Path(report_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    output = path.parent / f"self-test-{uuid4().hex}"
    output.mkdir()
    report = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)), "executable": sys.executable, "model_directory": str(model_directory()), "checks": {}}
    try:
        tracks = load_catalog()["tracks"]
        from .racing_lime import CIRCUITS
        assert len(tracks) >= 132 and {t["circuit"] for t in tracks} <= CIRCUITS.keys()
        assert sum(t["circuit"] == "오텀 링" for t in tracks) >= 10
        assert any(t["name"] == "SUGO 인터내셔널 레이싱 코스" for t in tracks)
        report["checks"]["tracks"] = len(tracks)
        from .widgets import TrackPicker
        picker = TrackPicker(load_catalog())
        for query in ("스고", "수고"):
            picker.combo.completer().setCompletionPrefix(query)
            assert picker.combo.completer().currentCompletion() == "SUGO 인터내셔널 레이싱 코스"
        for query in ("어텀", "autumn"):
            picker.combo.completer().setCompletionPrefix(query)
            assert picker.combo.completer().completionCount() == sum(t["circuit"] == "오텀 링" for t in tracks)
        report["checks"]["autumn_ring_search"] = True
        picker.manual.setChecked(True)
        picker.custom.setText("테스트 코스")
        custom = picker.make_round("R02")
        assert custom.track_name == "테스트 코스" and not custom.track_id
        report["checks"]["custom_track_and_sugo"] = True
        league = League("배포본 자체 검사")
        add_drivers(league, ["한글 드라이버", "Example Driver"])
        league.rounds = [Round("R01", tracks[0]["id"], tracks[0]["name"])]
        league.rules.weight = WeightRules(True, [30] + [0] * 15, 100)
        apply_results(league, league.rounds[0].id, {league.drivers[0].id: Result("FINISHED", 1, pole=True, fastest=True, weight=WeightRecord(actual=90))}, "자체 검사")
        assert league.rounds[0].results[league.drivers[0].id].weight == WeightRecord(90, 30, 100)
        report['checks']['weight_cap_and_calculation'] = True
        save_league(output / "league.gtlb", league)
        assert load_league(output / "league.gtlb") == league
        image = render_sheet(league, 1)
        save_png(output / "league.png", image, serialize_league(league))
        assert load_league(output / "league.png") == league
        assert standings(load_league(output / "league.png"))[0]["total"] == 31
        report["checks"]["json_png_roundtrip"] = True
        from .boards import Board
        from .png_data import read_png_document
        for name, scope in (("season", ""), ("race", league.rounds[0].id)):
            board = Board(round_id=scope, theme="lime")
            poster = output / f"{name}-lime.png"
            save_png(poster, render_sheet(league, 1, board), serialize_league(league), settings=board.settings(1))
            assert Board.restore(read_png_document(poster, with_settings=True)[1]) == (board, 1)
        report["checks"]["racing_lime"] = True
        from .banner_ui import BannerDialog
        from .racing_lime import banner_size
        editor = BannerDialog("", None, banner_size(1280))
        editor.slider.setValue(135)
        assert editor.view.framing.zoom == 135 and editor.view.image.width() == 3840
        editor.close()
        report["checks"]["banner_editor"] = True
        from dataclasses import replace
        from .boards import Framing
        from .racing_lime import DEFAULT, photo_data
        race = board.with_banner(photo_data(DEFAULT), Framing(zoom=140))
        season = replace(race, round_id="").with_banner("", Framing(zoom=115))
        poster = output / "separate-banners.png"
        save_png(poster, render_sheet(league, 1, season), serialize_league(league), settings=season.settings(1))
        restored, _ = Board.restore(read_png_document(poster, with_settings=True)[1])
        assert restored == season and replace(restored, round_id=race.round_id).photo == race.photo
        report["checks"]["separate_banners"] = True
        common = season.with_banner(race.photo, race.framing, "rounds")
        save_png(poster, render_sheet(league, 1, common), serialize_league(league), settings=common.settings(1))
        restored, _ = Board.restore(read_png_document(poster, with_settings=True)[1])
        assert restored == common and restored.current_banner == season.current_banner
        assert replace(restored, round_id="new").current_banner == race.current_banner
        report["checks"]["common_banner"] = True
        save_csv(output / "leaderboard.csv", league)
        assert (output / "leaderboard.csv").read_bytes().startswith(b"\xef\xbb\xbf")
        report["checks"]["visible_csv"] = True
        window = MainWindow(league)
        from PySide6.QtCore import QSettings
        window.enable_session(QSettings(str(output / 'settings.ini'), QSettings.Format.IniFormat), output / 'recovery')
        from .export_ui import ExportDialog
        window.set_theme("lime")
        preview = ExportDialog(league, window)
        assert preview.board.theme == "lime" and preview.theme.currentData() == "lime"
        preview.theme.setCurrentIndex(preview.theme.findData("dark"))
        assert preview.board.theme == "dark" and window.app_theme == "lime"
        preview.close()
        window.set_theme("light")
        report["checks"]["preview_follows_theme"] = True
        original_name = window.league.name
        window.league.name = '실행 취소 확인'
        window.mark_dirty()
        window.undo_work(True)
        assert window.league.name == original_name
        report['checks']['undo_workflow'] = True
        first = next(iter(window.row_widgets.values()))
        first[1].setValue(2)
        assert window.write_recovery()
        data, recovered_league = window.recovery.read(window.recovery.path)
        assert data['draft'] and recovered_league.name == original_name
        window.render_results()
        window.write_recovery()
        report['checks']['recovery_snapshot'] = True
        window.show()
        app.processEvents()
        window.grab().save(str(output / "ui.png"))
        updates = UpdateDialog(window)
        updates.show()
        app.processEvents()
        updates.grab().save(str(output / "updates.png"))
        assert not updates.download.isEnabled()
        report["checks"]["update_manifest_url"] = default_manifest_url()
        updates.reject()
        window.close()
        report["checks"]["qt_widgets"] = True
        recognizer = TextRecognizer()
        report["checks"]["onnx_cpu"] = True
        if screenshots:
            rows = [row for shot in screenshots for row in recognize_screenshot(shot, recognizer)]
            assert rows
            report["checks"]["ocr_rows"] = [{"position": r.position, "name": r.name, "status": r.status, "lap": r.best_lap_text} for r in rows]
        report["ok"] = True
    except Exception:
        report["ok"] = False
        report["error"] = traceback.format_exc()
    report["output"] = str(output)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1
