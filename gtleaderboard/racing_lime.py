"""Racing Lime poster masthead, including a portable optional banner."""
import base64
from functools import lru_cache
from pathlib import Path
import re

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter

from .catalog import load_catalog
from .domain import ValidationError
from .boards import Framing, race_caption
from .sheet_content import season_caption

BLACK = "#111511"
PAPER = "#eeeee5"
LIME = "#daec66"
DEFAULT = Path(__file__).parent / "data" / "spa.jpeg"
LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter
WRAP = Qt.TextWordWrap | Qt.TextWrapAnywhere


def photo_data(path):
    """Encode a bounded full-frame copy for later reframing, without EXIF."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isEmpty() or size.width() * size.height() > 34_000_000:
        raise ValidationError("JPG 또는 PNG 사진을 선택하세요. 최대 8K까지 지원합니다.")
    image = reader.read()
    if image.isNull():
        raise ValidationError("배너 사진을 읽지 못했습니다.")
    if max(image.width(), image.height()) > 3200:
        image = image.scaled(3200, 3200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    copy = QImage(image.size(), QImage.Format_RGB32)
    copy.fill(QColor(BLACK))
    painter = QPainter(copy)
    try:
        painter.drawImage(0, 0, image)
    finally:
        painter.end()
    for quality in (94, 85, 72, 55, 35):
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        if copy.save(buf, "JPEG", quality) and data.size() <= 3_000_000:
            return bytes(data.toBase64()).decode("ascii")
    raise ValidationError("배너 사진을 저장할 수 없습니다. 더 작은 사진을 선택하세요.")


def banner_size(width):
    area = min(width, 2000)
    return area, round(area * 0.213)


def initial_framing(photo):
    # The car in the bundled Spa shot sits slightly below the centre.
    return Framing() if photo else Framing(y=0.527)


def placement(image, target, framing):
    """Map the entire image into the banner, keeping the focus inside bounds."""
    ratio = (min if framing.fit else max)(target.width() / image.width(),
                                          target.height() / image.height())
    scale = ratio * framing.zoom / 100
    w, h = image.width() * scale, image.height() * scale

    def offset(span, length, focus):
        if length <= span:
            return (span - length) / 2
        return min(0, max(span - length, span / 2 - focus * length))

    return QRectF(target.x() + offset(target.width(), w, framing.x),
                  target.y() + offset(target.height(), h, framing.y), w, h)


def draw_banner(painter, image, target, framing):
    painter.save()
    try:
        painter.setClipRect(target)
        painter.fillRect(target, QColor(BLACK))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(placement(image, target, framing), image)
    finally:
        painter.restore()


@lru_cache(maxsize=2)
def banner(encoded):
    if not encoded:
        image = QImage(str(DEFAULT))
    else:
        try:
            data = QByteArray(base64.b64decode(encoded, validate=True))
        except ValueError as exc:
            raise ValidationError("배너 데이터가 손상되었습니다.") from exc
        buf = QBuffer(data)
        buf.open(QIODevice.ReadOnly)
        reader = QImageReader(buf, b"jpeg")
        size = reader.size()
        if size.isEmpty() or max(size.width(), size.height()) > 3200:
            raise ValidationError("배너 크기가 올바르지 않습니다.")
        image = reader.read()
    if image.isNull():
        raise ValidationError("레이싱 라임 배너를 불러올 수 없습니다.")
    return image


# Short display titles, never used to identify a track or change its saved name.
CIRCUITS = {
    "스파 프랑코샹": "SPA", "뉘르부르크링": "NÜRBURGRING", "도쿄 익스프레스웨이": "TOKYO",
    "스즈카 서킷": "SUZUKA", "마운트 파노라마": "BATHURST", "몬차 서킷": "MONZA",
    "르망 24시간 레이싱 서킷": "LE MANS", "드래곤 트레일": "DRAGON TRAIL",
    "교토 드라이빙 파크": "KYOTO", "인터라고스 서킷": "INTERLAGOS", "후지 스피드웨이": "FUJI",
    "Red Bull 링": "RED BULL RING", "브랜즈 해치": "BRANDS HATCH", "라구나 세카 레이스웨이": "LAGUNA SECA",
    "카탈루냐 서킷": "CATALUNYA", "레이크 마조레 - 서킷": "MAGGIORE", "레이크 루이스": "LAKE LOUISE",
    "굿우드": "GOODWOOD", "노던아일 스피드웨이": "NORTHERN ISLE", "트라이얼 마운틴 서킷": "TRIAL MOUNTAIN",
    "그랜드 밸리 - 하이웨이 1": "GRAND VALLEY", "딥 포레스트 레이스웨이": "DEEP FOREST",
    "데이토나 인터내셔널 스피드웨이": "DAYTONA", "미쉐린 레이스웨이 로드 애틀랜타": "ROAD ATLANTA",
    "브로드 빈 레이스웨이": "BROAD BEAN", "블루문 베이 스피드웨이": "BLUE MOON BAY",
    "사르데냐 로드 트랙": "SARDEGNA", "사르데냐 윈드밀": "SARDEGNA", "생트크루아 서킷": "SAINTE-CROIX",
    "스페셜 스테이지 - 루트 X": "ROUTE X", "아이거 북벽 코스": "EIGER", "알자스": "ALSACE",
    "야스 마리나 서킷": "YAS MARINA", "오토폴리스": "AUTOPOLIS", "왓킨스 글렌 인터내셔널": "WATKINS GLEN",
    "윌로 스프링스 레이스웨이": "WILLOW SPRINGS", "질 빌뇌브 서킷": "GILLES VILLENEUVE",
    "츠쿠바 서킷": "TSUKUBA", "콜로라도 스프링스": "COLORADO SPRINGS", "피셔맨 - 랜치": "FISHERMANS RANCH",
    "하이 스피드 링": "HIGH SPEED RING",
    "스포츠랜드 SUGO": "SUGO", "오텀 링": "AUTUMN RING",
    "사르데냐 - 로드 트랙": "SARDEGNA", "사르데냐 - 윈드밀": "SARDEGNA",
}


def headline(race):
    if not race:
        return "STANDINGS"
    for track in load_catalog()["tracks"]:
        if track["name"] == race.track_name or track["id"] == race.track_id:
            return CIRCUITS.get(track["circuit"], "RACE RESULTS")
    return CIRCUITS.get(race.track_name, "RACE RESULTS")


def display_font(size):
    font = QFont()
    font.setFamilies(["Arial", "Malgun Gothic"])
    if size > 25:
        font.setStretch(79)
    font.setBold(True)
    font.setPixelSize(size)
    return font


def masthead(league, race, width, board, painter=None):
    """Measure and paint with identical wrapping at either export scale."""
    def label(value, x, y, w, size, color=PAPER, align=LEFT):
        face = display_font(size)
        metrics = QFontMetricsF(face)
        flags = int(align | WRAP)
        height = int(metrics.boundingRect(QRectF(0, 0, w, 10000), flags, value).height()) + 5
        if painter:
            painter.setFont(face)
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x, y, w, height), flags, value)
        return height

    content = width - 64
    y = 15 + label(league.name, 32, 15, content, 27) + 10
    if painter:
        painter.fillRect(QRectF(32, y, content, 1.5), QColor(PAPER))
    title = headline(race)
    size = 152
    while size > 30 and QFontMetricsF(display_font(size)).horizontalAdvance(title) > content - 290:
        size -= 2
    if race:
        match = re.fullmatch(r"(?:R(?:OUND)?\s*)?(\d{1,3})", race.name.strip(), re.I)
        number = int(match[1]) if match else league.rounds.index(race) + 1
        count = f"{number:02d}"
        caption = race_caption(race)
    else:
        count = f"{sum(r.confirmed for r in league.rounds):02d} / {len(league.rounds):02d}"
        caption = season_caption(league)
    label(title, 30, y + (152-size)*0.55 - 9, content - 272, size)
    label("ROUND" if race else "ROUNDS", 32, y + 19, content, 27, LIME, RIGHT)
    label(count, 32, y + 46, content, 97 if race else 76, LIME, RIGHT)
    y += 165
    y += label(caption, 32, y, content, 21) + 18
    area, height = banner_size(width)
    if painter:
        photo = banner(board.photo)
        draw_banner(painter, photo, QRectF((width-area)/2, y, area, height),
                    board.framing or initial_framing(board.photo))
    return y + height
