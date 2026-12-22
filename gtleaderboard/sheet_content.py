"""Visible leaderboard values shared by PNG and CSV output."""


def season_caption(league):
    confirmed = sum(r.confirmed for r in league.rounds)
    return f"시즌 종합 기록     ·     드라이버 {len(league.drivers)}명     ·     {confirmed} / {len(league.rounds)} 라운드 완료"


def round_display(rnd, driver_id, points):
    if points is None:
        return ""
    result = rnd.results[driver_id]
    if result.status in ("FINISHED", "POINTS"):
        return points
    return result.status if points == 0 else f"{result.status} · {points}"


def bonus_description(bonus):
    if not bonus.enabled:
        return "사용 안 함"
    conditions = []
    if bonus.finished_only:
        conditions.append("완주자만")
    if bonus.top_n:
        conditions.append(f"결승 {bonus.top_n}위 이내")
    return " · ".join(conditions) or "추가 자격 제한 없음"


def stack_description(rules):
    return "보너스 중복 지급" if rules.stack_bonuses else "자격 충족 보너스 중 큰 점수 1개 지급"


def footer_note(league):
    note = "동점은 공동 순위 · 빈칸은 미진행 또는 해당 라운드 등록 전"
    if any(r.status == "POINTS" for rnd in league.rounds for r in rnd.results.values()):
        note += " · 이전 종합표에서 옮긴 점수 포함"
    return note


def weight_cells(row):
    weight = row['weight']
    if weight is None:
        return ('—', '—')
    return (f'{weight.change:+d}' if weight.change else '0', str(weight.planned))


def weight_summary(league):
    return f'웨이트 · 최근 기록 기준 증감 / 다음 경기 예정 (kg) · 누적 상한 {league.rules.weight.max_total}kg'


def weight_rule_lines(league):
    values = league.rules.weight.position_changes
    return [' · '.join(f'{i + 1}위 {values[i]:+d}' for i in range(start, start + 8)) for start in (0, 8)]


def is_champion(league, row):
    return bool(league.rounds) and all(r.confirmed for r in league.rounds) and row['rank'] == 1


def rank_display(league, row):
    if is_champion(league, row):
        return 'C'
    return row['rank'] if any(r.confirmed for r in league.rounds) else '—'
