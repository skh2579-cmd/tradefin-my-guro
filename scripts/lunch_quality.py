"""실습 C 3. 데이터 진단 — hanbit_lunch_log.csv 의 엉망인 곳을 종류별로 센다.

원본은 읽기만 한다. 결과: workbench/day3/outputs/lunch_quality.md
실행: uv run python scripts/lunch_quality.py
"""

import re
from pathlib import Path

import pandas as pd

SRC = Path("labs/day3/lab-c/hanbit_lunch_log.csv")
OUT = Path("workbench/day3/outputs/lunch_quality.md")

WEEKDAY_KO = "월화수목금토일"
WEEKDAY_EN = {"mon": "월", "tue": "화", "wed": "수", "thu": "목", "fri": "금", "sat": "토", "sun": "일"}
WEATHER_STD = {"맑음", "흐림", "비", "눈"}
MENU_ALIAS = {"돈까스", "카레라이스", "제육", "치킨마요덮밥", "김치 찌개"}
EVENT_ALIAS = {"외부손님", "전사교육"}


def blank(s: pd.Series) -> pd.Series:
    return s.isna() | (s.astype(str).str.strip() == "")


def parse_date(raw):
    """여러 날짜 표기를 Timestamp로 해석한다(진단용, 원본은 그대로)."""
    if pd.isna(raw):
        return pd.NaT
    s = str(raw).strip()
    m = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        return pd.Timestamp(y, mo, d)
    m = re.fullmatch(r"(\d{1,2})월\s*(\d{1,2})일", s)
    if m:
        mo, d = map(int, m.groups())
        y = 2025 if mo >= 10 else 2026  # 연도 없음: 10–12월 2025년, 1–9월 2026년
        return pd.Timestamp(y, mo, d)
    return pd.NaT


def norm_weekday(raw):
    if pd.isna(raw):
        return None
    s = str(raw).strip()
    if s and s[0] in WEEKDAY_KO:
        return s[0]
    return WEEKDAY_EN.get(s[:3].lower())


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(r"[^\d.\-]", "", regex=True), errors="coerce")


def examples(values, n=2):
    vals = [str(v) for v in values][:n]
    return " · ".join(f"`{v}`" for v in vals) if vals else "-"


def md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def main():
    df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False, na_values=[""])
    df.index = df.index + 2  # CSV 파일의 줄 번호(머리 줄 = 1)
    n = len(df)

    date = df["날짜"].map(parse_date)
    holiday = df["비고"].fillna("").str.strip() == "휴무"
    attend = to_num(df["출근예정"])
    meals = to_num(df["식수"])

    # 1. 기본 정보
    unparsed = date.isna().sum()

    # 2. 종류별
    issues = []

    m = ~df["날짜"].fillna("").str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    issues.append(("날짜 형식 섞임(YYYY-MM-DD 아님)", m.sum(), examples(df.loc[m, "날짜"])))

    wd_raw = df["요일"].fillna("")
    m = ~wd_raw.isin(list("월화수목금"))
    issues.append(("요일 표기 섞임(월–금 한 글자 아님)", m.sum(), examples(df.loc[m, "요일"])))

    actual_wd = date.map(lambda d: WEEKDAY_KO[d.weekday()] if pd.notna(d) else None)
    wrong_wd = df["요일"].map(norm_weekday) != actual_wd
    issues.append(("(참고) 적힌 요일 ≠ 실제 요일", wrong_wd.sum(),
                   examples(df.loc[wrong_wd, "날짜"] + " " + df.loc[wrong_wd, "요일"].fillna(""))))

    dup = date.notna() & date.duplicated(keep=False)
    issues.append(("같은 날짜가 두 줄", dup.sum(),
                   examples(df.loc[dup, "날짜"] + " / 식수 " + df.loc[dup, "식수"].fillna("빈칸"))))

    issues.append(("휴무 줄", holiday.sum(), examples(df.loc[holiday, "날짜"] + " " + df.loc[holiday, "비고"])))

    meal_blank = blank(df["식수"]) & ~holiday
    issues.append(("식수 빈칸(휴무 제외)", meal_blank.sum(),
                   examples(df.loc[meal_blank, "날짜"] + " / " + df.loc[meal_blank, "비고"].fillna(""))))

    valid = ~holiday & attend.notna() & meals.notna()
    impossible = valid & ((meals > attend) | (meals < attend * 0.2))
    issues.append(("불가능해 보이는 식수(출근예정보다 많음 · 20% 미만)", impossible.sum(),
                   examples(df.loc[impossible, "날짜"] + " 출근 " + df.loc[impossible, "출근예정"]
                            + " / 식수 " + df.loc[impossible, "식수"])))

    w = df["날씨"].fillna("")
    m = ~holiday & ~w.isin(WEATHER_STD)
    issues.append(("날씨 표기 섞임(맑음 · 흐림 · 비 · 눈 아님, 빈칸 포함, 휴무 제외)", m.sum(),
                   examples(df.loc[m, "날씨"].replace("", "(빈칸)").drop_duplicates())))

    t = df["최고기온"].fillna("")
    m = t.str.contains("℃|°C")
    issues.append(("최고기온 단위 붙음(℃ · °C)", m.sum(), examples(df.loc[m, "최고기온"])))
    m = ~holiday & (t.str.strip() == "")
    issues.append(("최고기온 빈칸(휴무 제외)", m.sum(), examples(df.loc[m, "날짜"])))

    mm = df["메인메뉴"].isin(MENU_ALIAS)
    issues.append(("메뉴 이름 섞임", mm.sum(), examples(df.loc[mm, "메인메뉴"].drop_duplicates())))
    me = df["행사"].isin(EVENT_ALIAS)
    issues.append(("행사 이름 섞임", me.sum(), examples(df.loc[me, "행사"].drop_duplicates())))

    m = ~holiday & blank(df["출근예정"])
    issues.append(("출근예정 빈칸(휴무 제외)", m.sum(), examples(df.loc[m, "날짜"])))

    # 3. 비고
    memo = df["비고"].dropna().value_counts()

    # 4. 사람이 정할 줄
    handwritten = df["비고"].fillna("").str.contains("수기 집계")
    decide = impossible | handwritten
    decide_rows = []
    for i in df.index[decide]:
        why = []
        if impossible[i]:
            why.append("식수 > 출근예정" if meals[i] > attend[i] else "식수 < 출근예정의 20%")
        if handwritten[i]:
            why.append("수기 집계")
        decide_rows.append((i, df.at[i, "날짜"], df.at[i, "출근예정"], df.at[i, "식수"],
                            df.at[i, "비고"] if pd.notna(df.at[i, "비고"]) else "", " · ".join(why)))

    # 쓰기
    parts = [
        "# 한빛식당 점심 기록 진단 (lunch_quality)",
        "",
        f"- 원본: `{SRC.as_posix()}` (읽기만 함) · 코드: `scripts/lunch_quality.py`",
        "- (가상) 한빛정밀(주) 본사 구내식당 실습용 가상 자료",
        "",
        "## 1. 줄 수 · 열 이름 · 날짜 범위",
        "",
        f"- 줄 수(머리 줄 제외): **{n}**",
        f"- 열 이름({len(df.columns)}개): " + " · ".join(df.columns),
        f"- 날짜 범위(여러 표기를 해석해 산출): **{date.min():%Y-%m-%d} – {date.max():%Y-%m-%d}**"
        + (f" (해석 못 한 날짜 {unparsed}줄)" if unparsed else ""),
        "",
        "## 2. 엉망인 곳 — 종류별",
        "",
        md_table(["종류", "줄 수", "예시 2개(원본 글자 그대로)"], issues),
        "",
        "## 3. 비고 열",
        "",
        md_table(["비고 글", "줄 수"], memo.items()),
        "",
        "## 4. 사람이 정해야 할 줄",
        "",
        "지울지 고칠지는 사람이 정한다(진단에서는 나열만 한다).",
        "",
        md_table(["CSV 줄", "날짜", "출근예정", "식수", "비고", "걸린 까닭"], decide_rows)
        if decide_rows else "없음",
        "",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print("\n".join(parts))


if __name__ == "__main__":
    main()
