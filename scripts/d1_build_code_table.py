"""1일차: payment_terms_raw 표기 → 표준 결제 코드 7종 매핑표 만들기.

원본(d1_buyers_raw.xlsx)은 읽기만 하고, 매핑표만 새 CSV로 저장한다.
표준 코드: TT_ADV · TT_SPLIT_30_70 · LC_SIGHT · LC_USANCE · DP · DA · OA
규칙은 '표기 안의 단어'만 보고 정한다. 근거 단어가 모호하면 '검토 필요'로 두고 추측하지 않는다.
마지막에 data_dictionary.xlsx의 payment_terms_map(실습 기본 코드표)과 대조만 한다(규칙에는 쓰지 않음).

실행: uv run python scripts/d1_build_code_table.py
결과: workbench/day1/outputs/d1_code_table.csv (utf-8-sig)
"""
import csv
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = "data/day1/d1_buyers_raw.xlsx"
DICT = "data/data_dictionary.xlsx"
OUT = "workbench/day1/outputs/d1_code_table.csv"
REVIEW = "검토 필요"
ORDER = ["TT_ADV", "TT_SPLIT_30_70", "LC_SIGHT", "LC_USANCE", "DP", "DA", "OA", REVIEW]


def find(pattern, text):
    """text에서 pattern에 맞는 원문 조각을 돌려준다(없으면 None)."""
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return m.group(0) if m else None


def classify(raw):
    """원천 표기 1개 → (표준 코드, 판단 근거, 확신)."""
    t = raw.strip()

    # 1) 한글 표기
    if t == "신용장 일람불":
        return "LC_SIGHT", "'신용장'(=L/C) + '일람불'(=at sight)", "높음"

    # 2) 신용장(L/C) — DP·DA보다 먼저 본다
    lc = find(r"\bL/?C\b", t)
    if lc:
        if w := find(r"\bsight\b", t):
            return "LC_SIGHT", f"'{lc}' + '{w}'(일람불)", "높음"
        if w := find(r"\busance\b", t):
            return "LC_USANCE", f"'{lc}' + '{w}'(기한부)", "높음"
        if w := find(r"\d+\s*days?", t):
            return "LC_USANCE", f"'{lc}' + '{w}'(일람불이 아닌 기간부 L/C)", "높음"
        return REVIEW, f"'{lc}'만 있고 일람불·기한부 구분 단어 없음", "낮음"

    # 3) 추심 — D/P · D/A
    if w := find(r"\bD/?P\b|documents against payment", t):
        return "DP", f"'{w}'(지급인도)", "높음"
    if w := find(r"\bD/A\b|\bDA\s*\d+|documents against acceptance", t):
        return "DA", f"'{w}'(인수인도)", "높음"

    # 4) 비율이 적힌 분할 조건
    pcts = re.findall(r"(\d+)\s*%", t)
    if pcts:
        adv = find(r"advance|before shipment", t)
        if sorted(pcts) == ["30", "70"] and adv:
            return "TT_SPLIT_30_70", f"'30%' + '{adv}' + '70%'(선수 30·잔금 70)", "높음"
        if pcts == ["100"] and adv:
            return "TT_ADV", f"'100%' + '{adv}'(전액 선적 전 송금)", "높음"
        return REVIEW, f"비율 {'/'.join(p + '%' for p in pcts)} — 표준 7종(30/70)에 맞는 코드 없음", "낮음"
    if w := find(r"\bT/?T\s*30\s*[/:]\s*70\b", t):
        return "TT_SPLIT_30_70", f"'{w}' — 비율만 있고 'advance' 단어 없음(관행상 선수 30·잔금 70)", "낮음"

    # 5) 선수금
    if w := find(r"in advance|before shipment|\badvance\b", t):
        return "TT_ADV", f"'{w}'(선적 전 송금)", "높음"

    # 6) 사후송금(외상)
    if w := find(r"\bO/A\b|\bO/A(?=\d)|\bOA\b|\bOA(?=\d)|open\s+acc(?:oun)?t", t):
        return "OA", f"'{w}'(Open Account)", "높음"
    if w := find(r"\bNet\s*\d+", t):
        return "OA", f"'{w}'(외상 기간 조건 — 서류 없이 기일 송금)", "높음"
    if (tt := find(r"\bT/?T\b", t)) and (w := find(r"\d+\s*days?\s*after\s*B/L", t)):
        return "OA", f"'{tt}' + '{w}'(선적 후 기일 송금)", "높음"
    if (tt := find(r"\bT/?T", t)) and (w := find(r"\d+\s*days?", t)):
        return "OA", f"'{tt}' + '{w}' — 'after B/L' 없음, 기산점 불명(선적 후 송금으로 해석)", "낮음"

    # 7) 송금 시점이 없는 T/T 단독
    if w := find(r"^\s*T/?T\s*$", t):
        return REVIEW, f"'{w}'만 있음 — 선수금인지 사후송금인지 시점 단어 없음", "낮음"

    return REVIEW, "판단할 단어 없음", "낮음"


df = pd.read_excel(SRC, sheet_name="buyers", dtype=object)
raws = df["payment_terms_raw"].drop_duplicates().tolist()
print("원천 고유 표기:", len(raws), "/ 전체 행:", len(df))

rows = []
for r in raws:
    code, basis, conf = classify(r)
    rows.append({"원래 표기": r, "표준 코드": code, "판단 근거": basis, "확신": conf})
table = pd.DataFrame(rows)
table["_o"] = table["표준 코드"].map(ORDER.index)
table["_k"] = table["원래 표기"].str.strip().str.upper()
table = table.sort_values(["_o", "_k", "원래 표기"]).drop(columns=["_o", "_k"])

# 앞뒤 공백도 '원래 표기' 그대로 보존(엑셀에서 잘리지 않게 전 필드 따옴표)
table.to_csv(OUT, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL)
print("저장:", OUT, table.shape)

# ---------- 요약 ----------
cnt = df["payment_terms_raw"].map(dict(zip(table["원래 표기"], table["표준 코드"])))
print("\n코드별: 표기 수 / 바이어 행 수")
for c in ORDER:
    print(f"  {c}: {(table['표준 코드'] == c).sum()} / {(cnt == c).sum()}")
print("확신:", table["확신"].value_counts().to_dict())
print("\n낮음·검토 필요 목록:")
print(table[table["확신"] == "낮음"].to_string(index=False))

# ---------- 실습 기본 코드표와 대조(검증용) ----------
m = pd.read_excel(DICT, sheet_name="payment_terms_map", header=2, dtype=object)
ref = dict(zip(m["raw_upper"], m["payment_method"]))
table["기본표"] = table["원래 표기"].str.strip().str.upper().map(ref)
has = table["기본표"].notna()
diff = table[has & (table["표준 코드"] != table["기본표"])]
print(f"\n기본 코드표에 있는 표기 {has.sum()}개 중 코드 일치 {has.sum() - len(diff)}개")
print("불일치:\n", diff[["원래 표기", "표준 코드", "기본표"]].to_string(index=False))
print("기본 코드표에 없는 표기:", table.loc[~has, "원래 표기"].map(repr).tolist())
