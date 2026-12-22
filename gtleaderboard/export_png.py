"""Deterministic, complete season sheets, independent of the editor viewport."""

from dataclasses import dataclass
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter

from .racing_lime import BLACK, LIME, PAPER, masthead
from .domain import ValidationError, standings, validate_league
from .storage import atomic_write
from .boards import Board, race_table, race_caption, race_note, season_note, highlights
from .sheet_content import is_champion, rank_display, bonus_description, round_display, season_caption, stack_description, weight_cells, weight_summary, weight_rule_lines

NAVY = "#142638"
INK = "#203449"
MUTED = "#607587"
TEAL = "#007f78"
WRAP = Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
CENTER = Qt.AlignmentFlag.AlignCenter


def font(size, bold=False):
    value = QFont("Malgun Gothic")
    value.setPixelSize(size)
    value.setBold(bold)
    return value


def text_height(text, width, size, bold=False):
    return QFontMetricsF(font(size, bold)).boundingRect(QRectF(0, 0, width, 10000), int(WRAP), str(text)).height()


@dataclass
class SheetLayout:
    width: int
    height: int
    columns: list[int]
    title_height: int
    header_height: int
    row_heights: list[int]
    rows: list
    footer_height: int
    headers: list[str] | None = None


DARK_COLORS = {
    NAVY: "#101c2c", INK: "#edf4fc", MUTED: "#acc0d5", TEAL: "#5be4cd",
    "#edf2f6": "#111b28", "#e4ecf2": "#26394d", "#ffffff": "#1c2b3c",
    "#f5f8fa": "#203145", "#e4f3ef": "#153d40", "#e3eaf0": "#32475a",
    "#eff3f6": "#162434", "#fff4d6": "#493c22", "#f5e4b5": "#594720",
    "#a47515": "#ffda74", "#723db0": "#d6afff",
}


LIME_COLORS = {
    NAVY: BLACK, INK: PAPER, MUTED: "#bac1b5", TEAL: LIME,
    "#edf2f6": BLACK, "#e4ecf2": LIME, "#ffffff": "#161b16",
    "#f5f8fa": "#1e241e", "#e4f3ef": "#283120", "#e3eaf0": "#384136",
    "#eff3f6": "#111511", "#fff4d6": "#493c22", "#f5e4b5": "#594720",
    "#a47515": "#ffda74", "#723db0": LIME,
}


def measure_sheet(league, board=Board()):
    validate_league(league)
    rnd = board.selected(league)
    if rnd:
        headers, rows = race_table(league, rnd, board)
        widths = {"결승": 80, "상태": 100, "베스트 랩": 145, "예선 폴": 94, "패스티스트랩": 124,
                  "벌점": 80, "증감 (kg)": 100, "예정 (kg)": 100, "획득 포인트": 122}
        columns = [widths.get(label, 0) for label in headers]
        columns[1] = max(260, 1216 - sum(columns))
        width = sum(columns) + 64
        title = int(text_height(league.name, width - 100, 30, True))
        caption = int(text_height(race_caption(rnd), width - 80, 17, True))
        height = masthead(league, rnd, width, board) if board.theme == "lime" else max(132, 73 + title + caption)
        heights = [max(43, int(text_height(row[1], columns[1] - 28, 17, True)) + 16) for row in rows]
        return SheetLayout(width, height + 54 + sum(heights) + 98, columns, height, 54, heights, rows, 98, headers)
    rows = standings(league)
    name_width = min(330, max(230, int(max((QFontMetricsF(font(17, True)).horizontalAdvance(d.name) for d in league.drivers), default=0)) + 32))
    round_width = max(132, (1280 - 64 - 60 - name_width - 116) // max(1, len(league.rounds)))
    columns = [60, name_width] + [round_width] * len(league.rounds) + ([100, 100] if league.rules.weight.enabled else []) + [116]
    if not league.rounds:
        columns[1] = max(columns[1], 1040)
    width = sum(columns) + 64
    title_height = max(118, int(text_height(league.name, width - 100, 30, True)) + 76)
    if board.theme == "lime":
        title_height = masthead(league, None, width, board)
    header_height = max([84] + [int(text_height(r.name, round_width - 20, 16, True) + text_height(r.track_name, round_width - 20, 13)) + 34 for r in league.rounds])
    row_heights = [max(36, int(text_height(r["name"], name_width - 28, 17, True)) + 14) for r in rows]
    for i, row in enumerate(rows):
        if any(highlights(r, row["id"], board) for r in league.rounds):
            row_heights[i] = max(52, row_heights[i])
    footer_height = 318 if league.rules.weight.enabled else 218
    return SheetLayout(width, title_height + header_height + sum(row_heights) + footer_height + 64, columns, title_height, header_height, row_heights, rows, footer_height)


def render_sheet(league, scale=2, board=Board()):
    """One image contains every driver/round; never truncate to fit a viewport."""
    layout = measure_sheet(league, board)
    race = board.selected(league)
    lime = board.theme == "lime"
    palette = {"dark": DARK_COLORS, "lime": LIME_COLORS}.get(board.theme, {})
    if scale not in (1, 2):
        raise ValidationError("PNG 해상도 배율은 1 또는 2여야 합니다.")
    if layout.width * layout.height * scale * scale > 60_000_000:
        raise ValidationError("전체 표가 이미지 크기 한도를 넘습니다. 기본 해상도를 선택하거나 드라이버·라운드 수를 줄여 주세요.")
    image = QImage(layout.width * scale, layout.height * scale, QImage.Format.Format_RGB32)
    if image.isNull():
        raise ValidationError("이미지를 만들 메모리가 부족합니다.")
    image.fill(QColor(palette.get("#edf2f6", "#edf2f6")))
    p = QPainter(image)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.scale(scale, scale)

        def rect(x, y, w, h, color):
            if color == TEAL:
                color = LIME if lime else "#116760" if palette else TEAL
            p.fillRect(QRectF(x, y, w, h), QColor(palette.get(color, color)))

        def text(x, y, w, h, value, size=16, color=INK, bold=False, align=LEFT):
            if lime and layout.title_height <= y < layout.title_height + layout.header_height:
                color, bold = BLACK, True
            p.setFont(font(size, bold))
            p.setPen(QColor(color if color == "#ffffff" else palette.get(color, color)))
            p.drawText(QRectF(x, y, w, h), int(align | WRAP), str(value))

        width = layout.width
        content = width - 64
        rect(0, 0, width, layout.title_height, NAVY)
        confirmed = sum(r.confirmed for r in league.rounds)
        if lime:
            masthead(league, race, width, board, p)
            rect(0, layout.title_height, width, layout.header_height, LIME)
        else:
            rect(32, 26, 34, 4, "#40d0b5")
        if race and not lime:
            title_h = int(text_height(league.name, width - 100, 30, True)) + 4
            text(78, 17, content - 46, 24, "GT LEAGUE  /  RACE RESULTS", 12, "#9cb6c8", True)
            text(32, 41, content, title_h, league.name, 30, "#ffffff", True)
            text(32, 46 + title_h, content, layout.title_height - title_h - 54, race_caption(race), 17, "#83ddcf", True)
        if race:
            headers, rows = layout.headers, layout.rows
            y = layout.title_height
            for i, (values, height) in enumerate(zip([headers] + rows, [layout.header_height] + layout.row_heights)):
                x = 32
                for col, (label, value, w) in enumerate(zip(headers, values, layout.columns)):
                    last = col == len(headers) - 1
                    if not i:
                        bg, fg = (TEAL, "#ffffff") if last else ("#e4ecf2", INK)
                        size, bold = 15, True
                    else:
                        bg = "#e4f3ef" if last else ("#ffffff" if i % 2 else "#f5f8fa")
                        fg = TEAL if last or col == 0 else INK
                        size, bold = (21 if last else 17), last or col in (0, 1)
                        if label in ("예선 폴", "패스티스트랩"):
                            fg, bold = ("#723db0" if label == "패스티스트랩" else TEAL), True
                    rect(x, y, w, height, bg)
                    pad = 14 if col == 1 else 4
                    text(x + pad, y, w - 2 * pad, height, value, size, fg, bold, LEFT if col == 1 else CENTER)
                    x += w
                if i and values[0] in (1, 2, 3):
                    rect(32, y, 4, height, ("#bc9135", "#8a9caa", "#ad8066")[values[0]-1])
                rect(32, y + height - 1, content, 1, "#e3eaf0")
                y += height
            text(32, y + 12, content, 30, race_note(), 13, MUTED)
            text(32, layout.height - 36, content, 22, "GTLeaderboard", 11, MUTED, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return image

        if not lime:
            text(78, 17, content - 46, 24, "GT LEAGUE  /  SEASON STANDINGS", 12, "#9cb6c8", True)
            text(32, 43, content, layout.title_height - 77, league.name, 30, "#ffffff", True)
            text(32, layout.title_height - 32, content, 22, season_caption(league), 13, "#b6cbd6")

        y = layout.title_height
        x = 32
        for index, col_width in enumerate(layout.columns):
            total = index == len(layout.columns) - 1
            rect(x, y, col_width, layout.header_height, TEAL if total else "#e4ecf2")
            if index == 0:
                text(x, y, col_width, layout.header_height, "순위", 14, bold=True, align=CENTER)
            elif index == 1:
                text(x + 14, y, col_width - 28, layout.header_height, "드라이버", 15, bold=True)
            elif total:
                text(x, y, col_width, layout.header_height, "총 포인트", 15, "#ffffff", True, CENTER)
            elif index >= 2 + len(league.rounds):
                label = "증감 (kg)" if index == 2 + len(league.rounds) else "예정 (kg)"
                text(x, y, col_width, layout.header_height, label, 14, TEAL, True, CENTER)
            else:
                rnd = league.rounds[index - 2]
                name_height = int(text_height(rnd.name, col_width - 20, 16, True)) + 4
                text(x + 10, y + 10, col_width - 20, name_height, rnd.name, 16, TEAL if rnd.confirmed else MUTED, True, CENTER)
                text(x + 10, y + 14 + name_height, col_width - 20, layout.header_height - name_height - 24, rnd.track_name, 13, MUTED, align=CENTER)
            x += col_width

        y += layout.header_height
        for index, (row, height) in enumerate(zip(layout.rows, layout.row_heights)):
            champion = is_champion(league, row)
            rect(32, y, content, height, "#fff4d6" if champion else ("#ffffff" if index % 2 == 0 else "#f5f8fa"))
            rank = row["rank"]
            if confirmed and rank <= 3:
                rect(32, y, 3, height, ("#bc9135", "#8a9caa", "#ad8066")[rank - 1])
            x = 32
            text(x, y, layout.columns[0], height, rank_display(league, row), 17, "#a47515" if champion else (TEAL if rank <= 3 and confirmed else MUTED), True, CENTER)
            x += layout.columns[0]
            text(x + 14, y, layout.columns[1] - 28, height, row["name"], 17, INK, True)
            x += layout.columns[1]
            for rnd, points, col_width in zip(league.rounds, row["points"], layout.columns[2:2 + len(league.rounds)]):
                result = rnd.results.get(row["id"]) if rnd.confirmed else None
                value, color, size = round_display(rnd, row["id"], points), INK, 17
                if result is not None and result.status not in ("FINISHED", "POINTS"):
                    color, size = MUTED, 13
                if not rnd.confirmed:
                    rect(x, y, col_width, height, "#eff3f6")
                mark = highlights(rnd, row["id"], board)
                text(x + 6, y, col_width - 12, height - (18 if mark else 0), value, size, color, align=CENTER)
                if mark:
                    text(x, y + height - 23, col_width, 20, mark, 13, "#723db0", True, CENTER)
                x += col_width
            if league.rules.weight.enabled:
                for value, col_width in zip(weight_cells(row), layout.columns[-3:-1]):
                    text(x, y, col_width, height, value, 16, TEAL, True, CENTER)
                    x += col_width
            rect(x, y, layout.columns[-1], height, "#f5e4b5" if champion else "#e4f3ef")
            text(x, y, layout.columns[-1], height, row["total"], 22, "#a47515" if champion else TEAL, True, CENTER)
            rect(32, y + height - 1, content, 1, "#e3eaf0")
            y += height

        y += 22
        gap = 20
        left_width = int(content * 0.63)
        right_x = 32 + left_width + gap
        right_width = content - left_width - gap
        rect(32, y, left_width, 172, "#ffffff")
        rect(right_x, y, right_width, 172, "#ffffff")
        if lime:
            rect(32, y, left_width, 2, LIME)
            rect(right_x, y, right_width, 2, LIME)
        text(48, y + 8, left_width - 32, 26, "순위별 배점", 15, TEAL if lime else INK, True)
        box_width = (left_width - 32) / 8
        for index, points in enumerate(league.rules.position_points):
            bx = 48 + (index % 8) * box_width
            by = y + 41 + (index // 8) * 45
            text(bx, by, box_width, 18, f"{index + 1}위", 12, MUTED, align=CENTER)
            text(bx, by + 18, box_width, 24, f"{points}", 17, INK, True, CENTER)
        status_line = "   ·   ".join(f"{s} {n}점" for s, n in league.rules.status_points.items())
        text(48, y + 139, left_width - 32, 24, status_line, 12, MUTED)
        text(right_x + 16, y + 8, right_width - 32, 26, "보너스 규정", 15, TEAL if lime else INK, True)
        for index, (name, rule) in enumerate((("예선 폴", league.rules.pole), ("패스티스트랩", league.rules.fastest))):
            by = y + 41 + index * 46
            text(right_x + 16, by, right_width - 142, 22, name, 14, INK, True)
            text(right_x + right_width - 130, by, 114, 22, f"+{rule.points}점" if rule.enabled else "미사용", 17, TEAL, True, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            text(right_x + 16, by + 22, right_width - 32, 22, bonus_description(rule), 12, MUTED)
        stack = stack_description(league.rules)
        text(right_x + 16, y + 139, right_width - 32, 24, stack, 12, MUTED)
        note = season_note(league, board)
        if league.rules.weight.enabled:
            text(32, y + 178, content, 26, weight_summary(league), 14, TEAL, True)
            for index, line in enumerate(weight_rule_lines(league)):
                text(32, y + 207 + index * 24, content, 24, line, 12, MUTED)
            y += 100
        text(32, y + 183, content, 25, note, 12, MUTED)
        text(32, layout.height - 28, content, 18, "GTLeaderboard", 11, MUTED, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    finally:
        p.end()
    return image


def save_png(path, image, league_document=None, *, settings=None):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValidationError("PNG 인코딩에 실패했습니다.")
    content = bytes(data)
    if league_document is not None:
        from .png_data import embed_document
        content = embed_document(content, league_document, settings=settings)
    atomic_write(path, content)
