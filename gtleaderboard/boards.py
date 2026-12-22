"""Presentation settings refer to stable round IDs. They never alter scoring."""
from dataclasses import asdict, dataclass, replace

from .domain import score, ValidationError
from .sheet_content import footer_note

MAX_BANNER_PHOTOS = 102  # 100 round overrides, season, and future rounds' default.
THEMES = {"light": "라이트", "dark": "다크", "lime": "레이싱 라임"}


@dataclass(frozen=True)
class Framing:
    """Focus in relative image coordinates, zoom as a percentage of cover."""
    x: float = 0.5
    y: float = 0.5
    zoom: int = 100
    fit: bool = False

    @classmethod
    def restore(cls, data):
        if not isinstance(data, dict):
            return None
        x, y, zoom, fit = (data.get(key) for key in ("x", "y", "zoom", "fit"))
        if (all(type(v) in (float, int) and 0 <= v <= 1 for v in (x, y))
                and type(zoom) is int and 100 <= zoom <= 400 and type(fit) is bool):
            return cls(x, y, zoom, fit)
        return None


@dataclass(frozen=True)
class Banner:
    photo: str = ""
    framing: Framing | None = None


@dataclass(frozen=True)
class Board:
    round_id: str = ""
    awards: frozenset[str] | None = None  # None also includes future rounds.
    theme: str = "light"
    # Empty ID is the season. Immutable snapshots keep saved dialogs independent.
    banners: tuple[tuple[str, Banner], ...] = ()
    round_default: Banner | None = None

    @property
    def inherits_banner(self):
        return bool(self.round_id and self.round_default is not None and self.round_id not in dict(self.banners))

    @property
    def current_banner(self):
        fallback = self.round_default if self.round_id else None
        return dict(self.banners).get(self.round_id, fallback or Banner())

    @property
    def photo(self):
        return self.current_banner.photo

    @property
    def framing(self):
        return self.current_banner.framing

    def with_banner(self, photo, framing=None, scope="current"):
        entry = Banner(photo, framing)
        entries = dict(self.banners)
        if scope in ("all", "rounds"):
            # Keep the season separate so a later rounds-only change never touches it.
            season = entry if scope == "all" else entries.get("", Banner())
            return replace(self, round_default=entry,
                           banners=(("", season),) if season != Banner() else ())
        if scope != "current":
            raise ValueError("지원하지 않는 배너 적용 범위입니다.")
        fallback = self.round_default if self.round_id else None
        if entry == (fallback or Banner()):
            entries.pop(self.round_id, None)
        else:
            entries[self.round_id] = entry
        return replace(self, banners=tuple(sorted(entries.items())))

    def use_common_banner(self):
        if self.round_default is None:
            return self
        return self.with_banner(self.round_default.photo, self.round_default.framing)

    def for_league(self, league):
        scopes = {""} | {r.id for r in league.rounds}
        return replace(self, banners=tuple(item for item in self.banners if item[0] in scopes))

    def shows(self, rnd):
        return self.awards is None or rnd.id in self.awards

    def selected(self, league):
        if not self.round_id:
            return None
        for rnd in league.rounds:
            if rnd.id == self.round_id and rnd.confirmed:
                return rnd
        raise ValidationError("선택한 라운드에 반영된 결과가 없습니다. 다른 이름으로 저장에서 표를 다시 선택하세요.")

    def settings(self, scale):
        photos = {}
        def encode(entry):
            index = photos.setdefault(entry.photo, len(photos)) if entry.photo else None
            return dict(image=index, framing=asdict(entry.framing) if entry.framing else None)

        banners = {key: encode(entry) for key, entry in self.banners}
        common = encode(self.round_default) if self.round_default is not None else None
        return dict(round_id=self.round_id, theme=self.theme, scale=scale,
                    photos=list(photos), banners=banners, round_default=common,
                    awards=None if self.awards is None else sorted(self.awards))

    @classmethod
    def restore(cls, settings):
        if not isinstance(settings, dict):
            return cls(), 1
        rid, theme = settings.get("round_id", ""), settings.get("theme")
        ids, scale = settings.get("awards"), settings.get("scale")
        if not isinstance(rid, str) or not isinstance(theme, str) or theme not in THEMES:
            return cls(), 1
        if ids is not None and (not isinstance(ids, list) or not all(isinstance(key, str) for key in ids)):
            return cls(), 1
        board = cls(rid, None if ids is None else frozenset(ids), theme)
        if "banners" not in settings:
            # Older PNGs stored one banner for the visible leaderboard.
            photo = settings.get("photo", "")
            if theme == "lime":
                board = board.with_banner(photo if valid_photo(photo) else "",
                                          Framing.restore(settings.get("framing")))
        else:
            photos, entries = settings.get("photos", []), settings["banners"]
            if (not isinstance(photos, list) or len(photos) > MAX_BANNER_PHOTOS
                    or not isinstance(entries, dict) or len(entries) > 101):
                raise ValidationError("배너 설정 목록이 올바르지 않습니다.")
            def decode(entry):
                if not isinstance(entry, dict):
                    raise ValidationError("배너 대상이 올바르지 않습니다.")
                index = entry.get("image")
                if index is not None and (type(index) is not int or not 0 <= index < len(photos)):
                    raise ValidationError("배너 사진을 찾을 수 없습니다.")
                photo = photos[index] if index is not None else ""
                if not valid_photo(photo):
                    raise ValidationError("배너 사진 데이터가 올바르지 않습니다.")
                return Banner(photo, Framing.restore(entry.get("framing")))

            default = settings.get("round_default")
            common = decode(default) if default is not None else None
            banners = []
            for key, entry in entries.items():
                if not isinstance(key, str):
                    raise ValidationError("배너 대상이 올바르지 않습니다.")
                value = decode(entry)
                # An empty override can intentionally select Spa instead of the shared photo.
                if value != Banner() or (key and common is not None):
                    banners.append((key, value))
            board = replace(board, banners=tuple(sorted(banners)), round_default=common)
        return board, scale if type(scale) is int and scale in (1, 2) else 1


def valid_photo(photo):
    return isinstance(photo, str) and len(photo) <= 4_000_000 and photo.isascii()


def highlights(rnd, driver_id, board):
    result = rnd.results.get(driver_id)
    if not rnd.confirmed or not result or not board.shows(rnd):
        return ""
    return " · ".join(label for label, earned in (("폴", result.pole), ("패랩", result.fastest)) if earned)


def lap_time(ms):
    if ms is None:
        return "—"
    return f"{ms // 60000}'{ms // 1000 % 60:02}.{ms % 1000:03}"


def race_table(league, rnd, board):
    """Keep official finishing order, even when the bonus changes point order."""
    headers = ["결승", "드라이버", "상태", "베스트 랩"]
    show = board.shows(rnd)
    if show:
        headers += ["예선 폴", "패스티스트랩"]
    headers.append("벌점")
    if league.rules.weight.enabled:
        headers += ["증감 (kg)", "예정 (kg)"]
    headers.append("획득 포인트")
    states = {"FINISHED": "완주", "POINTS": "점수 기록"}
    drivers = {d.id: d.name for d in league.drivers}
    rows = []
    for key in rnd.roster:
        result = rnd.results[key]
        values = [result.position or "—", drivers[key], states.get(result.status, result.status), lap_time(result.best_lap_ms)]
        if show:
            values.extend(["폴" if result.pole else "", "패랩" if result.fastest else ""])
        values.append(result.penalty or "—")
        if league.rules.weight.enabled:
            w = result.weight
            values.extend([f"{w.change:+d}" if w.change else "0", w.planned] if w else ["—", "—"])
        values.append(score(result, league.rules))
        rows.append(values)
    rows.sort(key=lambda v: (v[0] if isinstance(v[0], int) else 17, v[2] == "DNS", -v[-1]))
    return headers, rows


def race_caption(rnd):
    return f"{rnd.name}   /   {rnd.track_name}     ·     라운드 명단 {len(rnd.roster)}명"


def season_note(league, board):
    note = footer_note(league)
    if any(board.shows(r) and any(v.pole or v.fastest for v in r.results.values()) for r in league.rounds):
        note += " · 폴 = 예선 폴 / 패랩 = 패스티스트랩 (보너스 지급과 별개)"
    return note


def race_note():
    return "결승 순위 기준 · 획득 포인트는 보너스와 벌점 반영 · 확인되지 않은 기록은 — 표시"
