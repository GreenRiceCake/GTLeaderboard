"""Refresh factual Korean track names from the public official page. No JS execution."""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

SOURCE = "https://www.gran-turismo.com/kr/gt7/tracklist/"


def read(url):
    with urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def parse_tracks(source):
    # The site uses JSON strings or plain backtick literals. Never run JS.
    tracks = []
    for block in re.findall(r'\{[^{}]*\}', source):
        if "baseId" not in block:
            continue
        values = {}
        for key in ("id", "baseId", "nameBase", "nameLong", "countryName"):
            match = re.search(r'\b' + key + r'\s*:\s*("(?:\\.|[^"\\])*"|`[^`\\]*`)', block)
            if not match or "${" in match[1]:
                raise RuntimeError(f"코스 데이터의 {key} 필드를 확인하세요.")
            token = match[1]
            value = token[1:-1] if token.startswith("`") else json.loads(token)
            values[key] = value.replace("\u200b", "").strip()
            if not values[key]:
                raise RuntimeError(f"코스 데이터의 {key} 값이 비어 있습니다.")
        tracks.append({"id": values["id"], "base_id": values["baseId"], "circuit": values["nameBase"],
                       "name": values["nameLong"], "country": values["countryName"]})
    if (len(tracks) != len(re.findall(r'\bnameLong\s*:', source))
            or any(len({t[k] for t in tracks}) != len(tracks) for k in ("id", "name"))):
        raise RuntimeError("코스가 누락되었거나 중복되었습니다.")
    return sorted(tracks, key=lambda t: (t["circuit"], t["name"]))


def main():
    page = read(SOURCE)
    script = re.search(r'src="(/common/dist/gt7/tracklist/assets/index-[^"/]+\.js)"', page)
    if not script:
        raise RuntimeError("공식 페이지 구조가 변경되어 수동 확인이 필요합니다.")
    script_url = urljoin(SOURCE, script[1])
    app = read(script_url)
    module = re.search(r'\./tracks\.kr-[A-Za-z0-9_-]+\.js', app)
    if not module:
        raise RuntimeError("공식 한국어 코스 데이터 경로를 찾을 수 없습니다.")
    data_url = urljoin(script_url, module[0])
    source = read(data_url)
    tracks = parse_tracks(source)
    document = {"source": SOURCE, "data_source": data_url, "retrieved_at": date.today().isoformat(), "tracks": tracks}
    target = Path(__file__).resolve().parents[1] / "gtleaderboard" / "data" / "tracks_kr.json"
    previous = json.loads(target.read_text(encoding="utf-8"))["tracks"] if target.exists() else []
    missing = {t["id"] for t in previous} - {t["id"] for t in tracks}
    if len(tracks) < 132 or missing:
        raise RuntimeError(f"기존 코스가 누락되었거나 목록이 불완전합니다. 누락 ID: {sorted(missing)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(tracks)} layouts / {len({t['base_id'] for t in tracks})} base groups to {target}")


if __name__ == "__main__":
    main()

