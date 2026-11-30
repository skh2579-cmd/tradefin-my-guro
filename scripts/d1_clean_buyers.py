"""1일차: 바이어 원본 → 분석용 표 (메모리에서만 만든다. 원본 · 파일은 바꾸지 않는다).

근거: workbench/day1/outputs/d1_quality_report.md (진단 결과) · d1_code_table.csv (결제조건 코드표)

정리 규칙
  R1 중복: buyer_id 기준 첫 행만 남긴다(153 → 150). 남는 차이가 buyer_name 외에 있으면 멈춘다.
  R2 결제조건: payment_terms_raw 원문을 코드표 '원래 표기'와 글자 그대로 맞춰 payment_code ·
     payment_code_conf(확신)를 붙인다. 코드표에 없는 표기가 있으면 멈춘다(추측 금지).
  R3 연체일: 숫자는 그대로, '90일' · '381 days'처럼 숫자+단위는 숫자만 취한다.
     '확인중' · '-' 등 숫자가 없는 값은 결측(NaN)으로 두고 dpd_check=True. 0으로 채우지 않는다.
  R4 연체 여부: is_overdue = max_dpd_days > 0. 연체일 결측이면 판정도 결측(pd.NA).
  R5 국가: 분석 기준은 country_code. country_std = 코드별 최빈 표기(오타 · 약어 · 한글 정리).
  R6 통화: usd · US$ → USD, € → EUR, ¥ → JPY(currency_check=True, CNY 기호와 같아 확인 필요).
  R7 금액(ar_balance · overdue_amount): 쉼표 · 'USD ' 접두어 제거, 'k' = ×1,000,
     '약 11만9천' 같은 한글 어림값은 만 · 천 단위로 계산. k · 어림값은 *_approx=True(원장 확인 필요).
     빈칸은 결측 유지.
  R8 거래 시작일(since_date): 4개 형식을 명시 파싱(슬래시형은 DD/MM/YYYY로 해석).

사용: from scripts.d1_clean_buyers import build_analysis_table
      df, log = build_analysis_table()
실행: uv run python scripts/d1_clean_buyers.py   (규칙별 처리 건수 출력)
"""
from __future__ import annotations

import re
import sys
from datetime import datetime

import pandas as pd

SRC = "data/day1/d1_buyers_raw.xlsx"
CODE_TABLE = "workbench/day1/outputs/d1_code_table.csv"

CURRENCY_MAP = {"USD": "USD", "usd": "USD", "US$": "USD", "EUR": "EUR", "€": "EUR",
                "JPY": "JPY", "¥": "JPY", "CNY": "CNY"}
CURRENCY_CHECK = {"¥"}  # 표준화는 하되 확인 필요로 표시

DATE_FORMATS = ["%Y-%m-%d", "%b %d %Y", "%d/%m/%Y", "%Y.%m.%d"]


def _is_blank(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())


def parse_dpd(v):
    """R3. 반환 (값 또는 NaN, 확인필요 여부)."""
    if _is_blank(v):
        return float("nan"), True
    if isinstance(v, (int, float)):
        return float(v), False
    m = re.fullmatch(r"\s*(\d+)\s*(일|days?)?\s*", str(v), flags=re.IGNORECASE)
    if m:
        return float(m.group(1)), False
    return float("nan"), True


def parse_amount(v):
    """R7. 반환 (값 또는 NaN, 어림값 여부)."""
    if _is_blank(v):
        return float("nan"), False
    if isinstance(v, (int, float)):
        return float(v), False
    s = str(v).strip()
    if s.startswith("약"):  # 한글 어림값: 약 11만9천 / 약 7천
        body = s[1:].replace(" ", "")
        m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)만)?(?:(\d+(?:\.\d+)?)천)?", body)
        if not m or not any(m.groups()):
            raise ValueError(f"해석할 수 없는 금액: {v!r}")
        man, cheon = (float(g) if g else 0.0 for g in m.groups())
        return man * 10_000 + cheon * 1_000, True
    s = re.sub(r"^(USD|US\$|EUR|JPY|CNY)\s*", "", s, flags=re.IGNORECASE).replace(",", "")
    if s.lower().endswith("k"):
        return float(s[:-1]) * 1_000, True
    return float(s), False


def parse_date(v):
    """R8."""
    if isinstance(v, datetime):
        return pd.Timestamp(v)
    s = str(v).strip()
    for fmt in DATE_FORMATS:
        try:
            return pd.Timestamp(datetime.strptime(s, fmt))
        except ValueError:
            continue
    raise ValueError(f"해석할 수 없는 날짜: {v!r}")


def build_analysis_table(src: str = SRC, code_table: str = CODE_TABLE):
    """원본을 읽어 분석용 표(DataFrame)와 처리 기록(dict)을 돌려준다. 파일은 쓰지 않는다."""
    raw = pd.read_excel(src, sheet_name="buyers", dtype=object)
    codes = pd.read_csv(code_table, encoding="utf-8-sig")
    log: dict[str, object] = {"원본 행 수": len(raw)}

    # R1 중복
    dup = raw[raw["buyer_id"].duplicated(keep=False)]
    for bid, g in dup.groupby("buyer_id"):
        diff = [c for c in raw.columns if c != "buyer_name" and g[c].astype(str).nunique() > 1]
        if diff:
            raise ValueError(f"{bid}: buyer_name 외 열이 다름 {diff} — 사람 확인 필요")
    df = raw.drop_duplicates(subset="buyer_id", keep="first").reset_index(drop=True)
    log["R1 중복 제거 행"] = len(raw) - len(df)
    log["R1 제거된 buyer_id"] = sorted(dup["buyer_id"].unique())

    # R2 결제조건 코드
    m = dict(zip(codes["원래 표기"], codes["표준 코드"]))
    conf = dict(zip(codes["원래 표기"], codes["확신"]))
    missing = sorted(set(df["payment_terms_raw"]) - set(m))
    if missing:
        raise ValueError(f"코드표에 없는 결제조건 표기: {missing}")
    df["payment_code"] = df["payment_terms_raw"].map(m)
    df["payment_code_conf"] = df["payment_terms_raw"].map(conf)
    log["R2 결제조건 '확신 낮음' 바이어"] = int((df["payment_code_conf"] == "낮음").sum())

    # R3 · R4 연체일 · 연체 여부
    parsed = df["max_dpd_days"].map(parse_dpd)
    df["dpd_raw"] = df["max_dpd_days"]
    df["max_dpd_days"] = parsed.map(lambda t: t[0]).astype("Float64")
    df["dpd_check"] = parsed.map(lambda t: t[1])
    df["is_overdue"] = (df["max_dpd_days"] > 0).astype("boolean")  # NaN 비교 → <NA>
    log["R3 단위 글자 정리"] = int(df["dpd_raw"].map(lambda v: isinstance(v, str)).sum() - df["dpd_check"].sum())
    log["R3 연체일 결측(확인 필요)"] = df.loc[df["dpd_check"], "buyer_id"].tolist()

    # R5 국가 표준명
    std = df.groupby("country_code")["country"].agg(lambda s: s.value_counts().idxmax())
    df["country_std"] = df["country_code"].map(std)
    log["R5 국가명 고친 행"] = int((df["country"] != df["country_std"]).sum())

    # R6 통화
    bad = sorted(set(df["ar_currency"]) - set(CURRENCY_MAP))
    if bad:
        raise ValueError(f"규칙에 없는 통화 표기: {bad}")
    df["currency_check"] = df["ar_currency"].isin(CURRENCY_CHECK)
    df["ar_currency_raw"] = df["ar_currency"]
    df["ar_currency"] = df["ar_currency"].map(CURRENCY_MAP)
    log["R6 통화 고친 행"] = int((df["ar_currency"] != df["ar_currency_raw"]).sum())

    # R7 금액
    for col in ["ar_balance", "overdue_amount"]:
        p = df[col].map(parse_amount)
        df[f"{col}_raw"] = df[col]
        df[col] = p.map(lambda t: t[0]).astype("Float64")
        df[f"{col}_approx"] = p.map(lambda t: t[1])
        log[f"R7 {col} 글자→숫자"] = int(df[f"{col}_raw"].map(lambda v: isinstance(v, str)).sum())
        log[f"R7 {col} 어림값(확인 필요)"] = int(df[f"{col}_approx"].sum())

    # R8 날짜
    df["since_date_raw"] = df["since_date"]
    df["since_date"] = df["since_date"].map(parse_date)
    log["R8 날짜 범위"] = f"{df['since_date'].min():%Y-%m-%d} ~ {df['since_date'].max():%Y-%m-%d}"

    log["분석용 표 행 수"] = len(df)
    return df, log


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    table, log = build_analysis_table()
    for k, v in log.items():
        print(f"{k}: {v}")
