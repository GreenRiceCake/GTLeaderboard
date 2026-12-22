"""Spreadsheet-friendly CSV of visible sheet content, without project metadata."""
import csv
from io import StringIO

from .domain import standings, validate_league
from .sheet_content import rank_display, bonus_description, round_display, season_caption, stack_description, weight_cells, weight_summary, weight_rule_lines
from .storage import atomic_write
from .boards import Board, race_table, race_caption, race_note, season_note, highlights


def visible_rows(league, board=Board()):
    validate_league(league)
    race = board.selected(league)
    if race:
        headers, results = race_table(league, race, board)
        return [["GT LEAGUE  /  RACE RESULTS"], [league.name], [race_caption(race)], [], headers, *results, [], [race_note()]]
    rows = [
        ["GT LEAGUE  /  SEASON STANDINGS"], [league.name], [season_caption(league)], [],
        ["순위", "드라이버", *[r.name for r in league.rounds], *(["증감 (kg)", "예정 (kg)"] if league.rules.weight.enabled else []), "총 포인트"],
        ["", "", *[r.track_name for r in league.rounds], *(["", ""] if league.rules.weight.enabled else []), ""],
    ]
    for row in standings(league):
        values = [round_display(rnd, row["id"], points) for rnd, points in zip(league.rounds, row["points"])]
        for i, rnd in enumerate(league.rounds):
            mark = highlights(rnd, row["id"], board)
            if mark:
                values[i] = f"{values[i]} · {mark}"
        weights = weight_cells(row) if league.rules.weight.enabled else ()
        rows.append([rank_display(league, row), row["name"], *values, *weights, row["total"]])
    rows.extend([[], ["순위별 배점"]])
    for start in (0, 8):
        rows.append([f"{i + 1}위" for i in range(start, start + 8)])
        rows.append(league.rules.position_points[start:start + 8])
    rows.append([f"{status} {points}점" for status, points in league.rules.status_points.items()])
    rows.extend([[], ["보너스 규정"]])
    for name, rule in (("예선 폴", league.rules.pole), ("패스티스트랩", league.rules.fastest)):
        rows.append([name, f"+{rule.points}점" if rule.enabled else "미사용", bonus_description(rule)])
    rows.extend([[stack_description(league.rules)], []])
    if league.rules.weight.enabled:
        rows.extend([[weight_summary(league)], *[[line] for line in weight_rule_lines(league)], []])
    rows.extend([[season_note(league, board)], ["GTLeaderboard"]])
    return rows


def spreadsheet_cell(value):
    # Quoting alone does not prevent Excel from evaluating formula-like text.
    # Numeric points stay numeric, including legitimate negative totals.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def save_csv(path, league, board=Board()):
    rows = visible_rows(league, board)
    width = max(map(len, rows))
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    for row in rows:
        writer.writerow([spreadsheet_cell(v) for v in row] + [""] * (width - len(row)))
    atomic_write(path, stream.getvalue().encode("utf-8-sig"))
