"""실습 C 4. 정제 — workbench/day3/outputs/lunch_rules.md 의 규칙 표 그대로.

적용 순서: R1 → R2 → R3 → R4 → R5 → R10 → R6 → R7 → R8 → R9
R6 '수기 집계' 줄: 뺀다(수강생 결정)
원본은 읽기만 한다.
실행: uv run python scripts/lunch_clean.py
"""

import math
import re
from pathlib import Path

import pandas as pd

SRC = Path("labs/day3/lab-c/hanbit_lunch_log.csv")
OUT_DIR = Path("workbench/day3/outputs")
OUT_CSV = OUT_DIR / "lunch_clean.csv"
OUT_LOG = OUT_DIR / "lunch_clean_log.md"

HANDWRITTEN_DECISION = "뺀다"  # R6 '수기 집계' 줄: 뺀다 | ×10 보정

WEEKDAY_KO = "월화수목금토일"
WEATHER_MAP = {
    "맑음": "맑음", "맑": "맑음", "sunny": "맑음",
    "흐림": "흐림", "구름많음": "흐림", "cloudy": "흐림",
    "비": "비", "rain": "비", "우천": "비", "소나기": "비", "흐리고 비": "비",
    "눈": "눈", "snow": "눈",
}
MENU_MAP = {"돈까스": "돈가스", "카레라이스": "카레", "제육": "제육볶음",
            "치킨마요덮밥": "치킨마요", "김치 찌개": "김치찌개"}
EVENT_MAP = {"외부손님": "외부 손님 방문", "전사교육": "전사 교육"}


def s(x) -> str:
    return "" if pd.isna(x) else str(x).strip()


def parse_date(raw: str) -> str:
    t = s(raw)
    m = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", t)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})월\s*(\d{1,2})일", t)
        if not m:
            raise ValueError(f"해석할 수 없는 날짜: {raw!r}")
        mo, d = map(int, m.groups())
        y = 2025 if mo >= 10 else 2026
    return f"{y:04d}-{mo:02d}-{d:02d}"


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def main():
    df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False, na_values=[""])
    cols = list(df.columns)
    n0 = len(df)
    log = []  # (규칙, 할 일, 고친(뺀) 줄 수, 남은 줄 수)

    # R1 날짜
    new_date = df["날짜"].map(parse_date)
    changed = (new_date != df["날짜"].map(s)).sum()
    df["날짜"] = new_date
    log.append(("R1", "날짜를 YYYY-MM-DD로", changed, len(df)))

    # R2 요일 다시 계산 — 실제 요일과 달랐던 줄만 센다
    actual = pd.to_datetime(df["날짜"]).dt.weekday.map(lambda i: WEEKDAY_KO[i])
    en = {"mon": "월", "tue": "화", "wed": "수", "thu": "목", "fri": "금", "sat": "토", "sun": "일"}
    written = df["요일"].map(lambda v: s(v)[0] if s(v)[:1] in WEEKDAY_KO else en.get(s(v)[:3].lower()))
    changed = (written != actual).sum()
    df["요일"] = actual
    log.append(("R2", "요일을 날짜에서 다시 계산(실제와 달랐던 줄)", changed, len(df)))

    # R3 휴무 빼기
    m = df["비고"].map(s) == "휴무"
    df = df[~m]
    log.append(("R3", "휴무 줄 빼기", m.sum(), len(df)))

    # R4 같은 날짜 두 줄 — 재집계 줄, 없으면 나중 줄
    df = df.reset_index(drop=True)
    keep = []
    for _, g in df.groupby("날짜", sort=False):
        re_rows = g[g["비고"].map(s).str.contains("재집계")]
        keep.append(re_rows.index[-1] if len(re_rows) else g.index[-1])
    removed = len(df) - len(keep)
    df = df.loc[sorted(keep)]
    log.append(("R4", "같은 날짜 두 줄 중 하나만 남기기", removed, len(df)))

    # R5 식수 빈칸 빼기
    m = df["식수"].map(s) == ""
    df = df[~m]
    log.append(("R5", "식수 빈칸 줄 빼기", m.sum(), len(df)))

    # R10 출근예정 빈칸 채우기 — 같은 요일 바로 앞 4개(출근예정 있는 줄)의 median, 반올림
    df = df.sort_values("날짜", kind="stable").reset_index(drop=True)
    orig_attend = pd.to_numeric(df["출근예정"], errors="coerce")
    filled = 0
    for i in df.index[orig_attend.isna()]:
        prev = orig_attend[(df["요일"] == df.at[i, "요일"]) & (df["날짜"] < df.at[i, "날짜"]) & orig_attend.notna()]
        prev4 = prev.tail(4)
        if len(prev4) == 0:
            raise ValueError(f"R10: 앞 기록이 없음 {df.at[i, '날짜']}")
        df.at[i, "출근예정"] = str(round_half_up(prev4.median()))
        filled += 1
    log.append(("R10", "출근예정 빈칸 채우기(같은 요일 앞 4개 median)", filled, len(df)))

    # R6 불가능한 식수 · 수기 집계
    attend = pd.to_numeric(df["출근예정"])
    meals = pd.to_numeric(df["식수"])
    hand = df["비고"].map(s).str.contains("수기 집계")
    impossible = (meals > attend) | (meals < attend * 0.2)
    if HANDWRITTEN_DECISION == "뺀다":
        drop = impossible | hand
        boosted = 0
    else:  # ×10 보정
        df.loc[hand, "식수"] = (meals[hand] * 10).astype(int).astype(str)
        drop = impossible & ~hand
        boosted = hand.sum()
    df = df[~drop]
    log.append(("R6", f"불가능한 식수 줄 빼기 · 수기 집계 줄: {HANDWRITTEN_DECISION}",
                drop.sum() + boosted, len(df)))

    # R7 날씨
    before = df["날씨"].map(s)
    after = before.map(lambda w: WEATHER_MAP.get(w, "모름") if w else "모름")
    unknown = sorted(set(before[(after == "모름") & (before != "")]))
    if unknown:
        raise ValueError(f"R7: 표에 없는 날씨 표기 {unknown}")
    changed = (before != after).sum()
    df["날씨"] = after
    log.append(("R7", "날씨를 맑음 · 흐림 · 비 · 눈(빈칸 → 모름)으로", changed, len(df)))

    # R8 최고기온
    before = df["최고기온"].map(lambda v: "" if pd.isna(v) else str(v))
    after = before.str.replace("℃", "", regex=False).str.replace("°C", "", regex=False).str.replace(r"\s", "", regex=True)
    changed = (before != after).sum()
    df["최고기온"] = after
    log.append(("R8", "최고기온 단위 · 공백 떼기", changed, len(df)))

    # R9 이름 통일 — 메뉴와 행사를 따로 세어 더한다
    menu_c = df["메인메뉴"].map(s).isin(MENU_MAP).sum()
    event_c = df["행사"].map(s).isin(EVENT_MAP).sum()
    df["메인메뉴"] = df["메인메뉴"].map(s).replace(MENU_MAP)
    df["행사"] = df["행사"].map(s).replace(EVENT_MAP)
    log.append(("R9", f"메뉴 · 행사 이름 통일(메뉴 {menu_c} + 행사 {event_c})", menu_c + event_c, len(df)))

    # 마무리
    df["월급날"] = (df["월급날"].map(s) == "Y").astype(int)
    df["출근예정"] = pd.to_numeric(df["출근예정"]).astype(int)
    df["식수"] = pd.to_numeric(df["식수"]).astype(int)
    df["비고"] = df["비고"].map(s)
    df = df.sort_values("날짜").reset_index(drop=True)[cols]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    lines = [
        "# 정제 기록 (lunch_clean_log)",
        "",
        f"- 원본 `{SRC.as_posix()}` {n0}줄 → `{OUT_CSV.as_posix()}` **{len(df)}줄**",
        f"- R6 '수기 집계' 줄: **{HANDWRITTEN_DECISION}**",
        "- 세는 법: 각 규칙을 적용할 때 남아 있는 줄에서 셉니다. R2는 실제 요일과 달랐던 줄만, R9는 메뉴와 행사를 따로 세어 더합니다.",
        "",
        "| 순서 | 규칙 | 할 일 | 고친(뺀) 줄 수 | 적용 뒤 남은 줄 |",
        "|---|---|---|---|---|",
    ]
    for k, (rule, what, c, left) in enumerate(log, 1):
        lines.append(f"| {k} | {rule} | {what} | {int(c)} | {left} |")
    lines.append("")
    OUT_LOG.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"열 {len(df.columns)}개: {' · '.join(df.columns)} · 날짜 {df['날짜'].min()} – {df['날짜'].max()}")


if __name__ == "__main__":
    main()
