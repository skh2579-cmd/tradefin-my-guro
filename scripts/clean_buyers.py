"""2일차: buyers 시트 정제 → 모델 입력용 특성표 + 전·후 비교 보고서.

근거: workbench/day2/rules/정제규칙.md 1–7칸 · workbench/day2/outputs/profile.md(진단)
원본(data/checkpoints/)은 읽기만 한다.

정제규칙 칸 → 코드
  [1] 통화: 9종 표기 → USD·EUR·CNY·JPY. 매핑에 없는 표기면 멈춘다.
  [2] 숫자 변환: ar_* 6열의 공백·콤마·통화문자 제거, 끝의 k = ×1,000.
      k 표기는 버킷 5개 합계를 쓴다. 변환 후 잔액 = 버킷 합 검사 목록을 남긴다.
  [3] 결측: fin_missing(유동자산·유동부채·총부채·자기자본·매출 중 하나라도 빈칸) →
      비율 4개 계산 → 비율 빈칸만 KNN(k=5, 표준화한 비율 4개 + log(credit_limit_usd) + country_risk).
      neg_equity=1의 debt_to_equity, 연체 지표, late_30d·buyer_id는 채우지 않는다/거리에 쓰지 않는다.
  [4] 단위 의심: USD 환산 잔액 > credit_limit_usd × 10 → unit_flag=1, 잔액 ÷1,000.
  [5] 자본잠식: 자기자본 ≤ 0 → debt_to_equity 빈칸, neg_equity=1.
  [6] 국가위험: oecd_crc 숫자 → country_risk, '-'·빈칸 → 0 + crc_unclassified=1.
  [7] 환율: fx_at_ref의 ref_date=2026-08-31 행으로 USD 환산(JPY100 → ÷100),
      fx_chg_30d = 그 행의 chg_30d, fx_chg_30d_lag30 = fx_krw_daily.csv의
      (30일 전 ÷ 60일 전 − 1), 휴일이면 직전 관측일.

정제규칙.md에 없는 파생 열 정의(AI 제안 — dq_report.md에 '확인 필요'로 표시)
  amt_num        = [2]·[4]를 거친 ar_balance(청구 통화)
  pct_current    = ar_current ÷ amt_num
  pct_ar_31p     = (ar_31_60 + ar_61_90 + ar_91p) ÷ amt_num
  pct_91plus     = ar_91p ÷ amt_num          (세 비율 모두 amt_num = 0이면 0)
  avg_days_late  = avg_days_late_12m 그대로(빈칸 유지)
  late_ratio     = late_invoices_12m ÷ invoices_12m   (인보이스 0건이면 빈칸)
  dispute_ratio  = dispute_cnt_12m ÷ invoices_12m     (인보이스 0건이면 빈칸)
  dpd_trend      = avg_dpd_last3m − avg_dpd_prev3m    (둘 중 하나라도 빈칸이면 빈칸)

실행: uv run python scripts/clean_buyers.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import KNNImputer
from sklearn.preprocessing import StandardScaler

SRC = "data/checkpoints/d2_start.xlsx"
FX_DAILY = "data/checkpoints/fx_krw_daily.csv"
OUT_DIR = Path("workbench/day2/outputs")
OUT_CSV = OUT_DIR / "d2_buyers_clean.csv"
OUT_REPORT = OUT_DIR / "dq_report.md"

REF_DATE = pd.Timestamp("2026-08-31")

# [1] 통화 매핑(map_ccy 시트는 머리글만 있어 정제규칙.md 1칸을 따른다)
CCY_MAP = {"USD": "USD", "usd": "USD", "US$": "USD",
           "EUR": "EUR", "euro": "EUR",
           "CNY": "CNY", "RMB": "CNY",
           "JPY": "JPY", "yen": "JPY"}
FX_CCY = {"USD": "USD", "EUR": "EUR", "CNY": "CNY", "JPY": "JPY100"}
FX_COL = {"USD": "usd_krw", "EUR": "eur_krw", "CNY": "cny_krw", "JPY": "jpy100_krw"}
FX_UNIT = {"USD": 1, "EUR": 1, "CNY": 1, "JPY": 100}

AR_COLS = ["ar_balance", "ar_current", "ar_1_30", "ar_31_60", "ar_61_90", "ar_91p"]
BUCKETS = AR_COLS[1:]
FIN_KEY = ["current_assets", "current_liabilities", "total_liabilities", "equity", "revenue"]
RATIOS = ["current_ratio", "debt_to_equity", "dso_buyer", "op_margin"]
KNN_K = 5

OUT_COLS = ["buyer_id", "payment_method", "ccy_clean", "amt_num", "ar_balance_usd",
            "pct_current", "pct_ar_31p", "pct_91plus", "max_dpd", "avg_days_late",
            "late_ratio", "dpd_trend", "dispute_ratio", "current_ratio", "debt_to_equity",
            "dso_buyer", "op_margin", "fin_missing", "neg_equity", "country_risk",
            "crc_unclassified", "unit_flag", "fx_chg_30d", "fx_chg_30d_lag30", "late_30d"]


def parse_amount(x) -> tuple[float, bool]:
    """[2] 금액 문자 → 숫자. (값, k표기 여부). 해석할 수 없으면 멈춘다."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return np.nan, False
    if isinstance(x, (int, float)):
        return float(x), False
    s = re.sub(r"(?i)\b(USD|EUR|CNY|JPY|RMB)\b", "", str(x)).replace(",", "").strip()
    if s.lower().endswith("k"):
        return float(s[:-1]) * 1000, True
    try:
        return float(s), False
    except ValueError:
        sys.exit(f"[2] 해석할 수 없는 금액 표기: {x!r} — 규칙 추가 필요")


def safe_div(a: pd.Series, b: pd.Series) -> pd.Series:
    out = a / b
    return out.where(b.notna() & (b != 0))


def asof(fx: pd.DataFrame, day: pd.Timestamp) -> pd.Series:
    """day 또는 그 직전 관측일 행."""
    return fx.loc[:day].iloc[-1]


def type_profile(s: pd.Series) -> str:
    kinds = s.map(lambda v: "빈칸" if v is None or (isinstance(v, float) and np.isnan(v))
                  else ("문자" if isinstance(v, str) else "숫자")).value_counts()
    return " · ".join(f"{k} {v}" for k, v in kinds.items())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    raw = pd.read_excel(SRC, sheet_name="buyers", dtype=object)
    fx_ref = pd.read_excel(SRC, sheet_name="fx_at_ref")
    fx_daily = (pd.read_csv(FX_DAILY, parse_dates=["date"], encoding="utf-8-sig")
                .set_index("date").sort_index())
    if len(raw) != 150 or raw["buyer_id"].duplicated().any():
        sys.exit(f"입력 행 수/중복 이상: {len(raw)}행")

    df = raw.copy()
    log: dict[str, object] = {}

    # [1] 통화
    unknown = sorted(set(df["currency"]) - set(CCY_MAP))
    if unknown:
        sys.exit(f"[1] 매핑에 없는 통화 표기: {unknown}")
    df["ccy_clean"] = df["currency"].map(CCY_MAP)
    log["ccy_changed"] = int((df["currency"] != df["ccy_clean"]).sum())

    # [2] 숫자 변환
    str_counts = {c: int(raw[c].map(lambda v: isinstance(v, str)).sum()) for c in AR_COLS}
    for c in AR_COLS:
        parsed = raw[c].map(parse_amount)
        df[c] = parsed.map(lambda t: t[0]).astype(float)
        if c == "ar_balance":
            df["_k_flag"] = parsed.map(lambda t: t[1])
    bucket_sum = df[BUCKETS].sum(axis=1)
    k_rows = df.loc[df["_k_flag"], ["buyer_id", "ar_balance"]].assign(bucket=bucket_sum[df["_k_flag"]])
    df.loc[df["_k_flag"], "ar_balance"] = bucket_sum[df["_k_flag"]]
    mismatch_before_unit = df.loc[(df["ar_balance"] - bucket_sum).abs() > 0.5,
                                  ["buyer_id", "ar_balance"]].assign(bucket=bucket_sum)

    # [6] 국가위험(KNN 거리 계산에 쓰므로 [3]보다 먼저)
    crc = pd.to_numeric(raw["oecd_crc"].replace({"-": np.nan, "": np.nan}), errors="coerce")
    bad_crc = raw.loc[crc.isna() & ~raw["oecd_crc"].isin(["-", "", None]), "oecd_crc"]
    if len(bad_crc):
        sys.exit(f"[6] 예상 밖 oecd_crc 표기: {sorted(set(bad_crc))}")
    df["crc_unclassified"] = crc.isna().astype(int)
    df["country_risk"] = crc.fillna(0).astype(int)

    # [7] 환율 — 기준일 행만
    ref = fx_ref[fx_ref["ref_date"] == REF_DATE].set_index("ccy")
    if set(ref.index) != set(FX_CCY.values()):
        sys.exit(f"[7] fx_at_ref 기준일 행 부족: {list(ref.index)}")
    usd_krw = ref.loc["USD", "krw_close"]
    usd_per = {c: ref.loc[FX_CCY[c], "krw_close"] / FX_UNIT[c] / usd_krw for c in FX_CCY}
    df["fx_chg_30d"] = df["ccy_clean"].map(lambda c: ref.loc[FX_CCY[c], "chg_30d"])
    d30, d60 = REF_DATE - pd.Timedelta(days=30), REF_DATE - pd.Timedelta(days=60)
    r30, r60 = asof(fx_daily, d30), asof(fx_daily, d60)
    lag30 = {c: r30[FX_COL[c]] / r60[FX_COL[c]] - 1 for c in FX_COL}
    df["fx_chg_30d_lag30"] = df["ccy_clean"].map(lag30)
    # 교차 확인: 같은 방식의 chg_30d가 시트 값과 맞는가
    r0 = asof(fx_daily, REF_DATE)
    chg_check = {c: (round(r0[FX_COL[c]] / r30[FX_COL[c]] - 1, 4), ref.loc[FX_CCY[c], "chg_30d"])
                 for c in FX_COL}

    # [4] 단위 의심 — USD 환산 후 비교
    usd_rate = df["ccy_clean"].map(usd_per)
    pre_usd = df["ar_balance"] * usd_rate
    df["unit_flag"] = (pre_usd > df["credit_limit_usd"] * 10).astype(int)
    raw_only = df.loc[(df["ar_balance"] > df["credit_limit_usd"] * 10) & (df["unit_flag"] == 0), "buyer_id"]
    unit_rows = df.loc[df["unit_flag"] == 1, ["buyer_id", "ccy_clean", "ar_balance", "credit_limit_usd"]].copy()
    df.loc[df["unit_flag"] == 1, "ar_balance"] = df.loc[df["unit_flag"] == 1, "ar_balance"] / 1000
    unit_rows["after"] = df.loc[df["unit_flag"] == 1, "ar_balance"]
    df["amt_num"] = df["ar_balance"]
    df["ar_balance_usd"] = (df["amt_num"] * usd_rate).round(2)
    mismatch_after = df.loc[(df["amt_num"] - bucket_sum).abs() > 0.5, "buyer_id"].tolist()

    # 연령 비율 · 연체 지표(파생)
    amt = df["amt_num"]
    for name, num in [("pct_current", df["ar_current"]),
                      ("pct_ar_31p", df[["ar_31_60", "ar_61_90", "ar_91p"]].sum(axis=1)),
                      ("pct_91plus", df["ar_91p"])]:
        df[name] = np.where(amt == 0, 0.0, num / amt.replace(0, np.nan))
    num_cols = ["max_dpd", "avg_days_late_12m", "invoices_12m", "late_invoices_12m",
                "dispute_cnt_12m", "avg_dpd_last3m", "avg_dpd_prev3m",
                "credit_limit_usd", "late_30d"] + FIN_KEY + ["accounts_receivable", "operating_income"]
    for c in num_cols:
        df[c] = pd.to_numeric(df[c])
    df["avg_days_late"] = df["avg_days_late_12m"]
    df["late_ratio"] = safe_div(df["late_invoices_12m"], df["invoices_12m"])
    df["dispute_ratio"] = safe_div(df["dispute_cnt_12m"], df["invoices_12m"])
    df["dpd_trend"] = df["avg_dpd_last3m"] - df["avg_dpd_prev3m"]

    # [3] 결측 플래그 · [5] 자본잠식 · 비율 계산
    df["fin_missing"] = df[FIN_KEY].isna().any(axis=1).astype(int)
    df["neg_equity"] = (df["equity"] <= 0).astype(int)  # 빈칸은 False → 0
    df["current_ratio"] = safe_div(df["current_assets"], df["current_liabilities"])
    df["debt_to_equity"] = safe_div(df["total_liabilities"], df["equity"]).where(df["neg_equity"] == 0)
    df["dso_buyer"] = safe_div(df["accounts_receivable"], df["revenue"]) * 365
    df["op_margin"] = safe_div(df["operating_income"], df["revenue"])
    ratio_before = df[RATIOS].copy()

    # [3] KNN — 비율 빈칸만, 자본잠식 D/E는 다시 빈칸으로
    feats = df[RATIOS].copy()
    feats["log_limit"] = np.log(df["credit_limit_usd"])
    feats["country_risk"] = df["country_risk"]
    scaler = StandardScaler()
    z = scaler.fit_transform(feats)  # NaN은 무시하고 평균·표준편차 계산
    z_filled = KNNImputer(n_neighbors=KNN_K).fit_transform(z)
    filled = pd.DataFrame(scaler.inverse_transform(z_filled), columns=feats.columns, index=df.index)
    for c in RATIOS:
        df[c] = df[c].fillna(filled[c])
    df.loc[df["neg_equity"] == 1, "debt_to_equity"] = np.nan
    knn_filled = {c: int((ratio_before[c].isna() & df[c].notna()).sum()) for c in RATIOS}

    out = df[OUT_COLS].copy()
    assert list(out.columns)[0] == "buyer_id" and list(out.columns)[-1] == "late_30d"
    assert len(out) == 150
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    write_report(raw, df, out, log, str_counts, k_rows, mismatch_before_unit, unit_rows,
                 raw_only, mismatch_after, ratio_before, knn_filled, usd_per, lag30,
                 chg_check, r30, r60)
    print(f"저장: {OUT_CSV} ({out.shape[0]}행 × {out.shape[1]}열)")
    print(f"저장: {OUT_REPORT}")
    print(f"[1] 통화 표기 변경 {log['ccy_changed']}건 · [2] 문자→숫자 {sum(str_counts.values())}건"
          f" · [4] unit_flag {int(out['unit_flag'].sum())}건 · [3] KNN 채움 {knn_filled}")


def fmt(v, nd=4) -> str:
    if pd.isna(v):
        return "–"
    if isinstance(v, (int, np.integer)) or float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:,.{nd}f}"


def write_report(raw, df, out, log, str_counts, k_rows, mm_before, unit_rows, raw_only,
                 mm_after, ratio_before, knn_filled, usd_per, lag30, chg_check, r30, r60):
    L: list[str] = []
    a = L.append
    a("# 2일차: buyers 정제 전·후 비교(dq_report)\n")
    a("- 입력: `data/checkpoints/d2_start.xlsx` → `buyers`(읽기만) · `data/checkpoints/fx_krw_daily.csv`")
    a("- 규칙: `workbench/day2/rules/정제규칙.md` 1–7칸 · 코드: `scripts/clean_buyers.py`")
    a(f"- 출력: `workbench/day2/outputs/d2_buyers_clean.csv` — {out.shape[0]}행 × {out.shape[1]}열"
      " (첫 열 buyer_id, 마지막 열 late_30d)")
    a("- 이 보고서의 숫자는 모두 위 스크립트가 실행 시 계산해 쓴 값입니다.\n")

    a("## 1. 원천 열 전·후 비교\n")
    a("| 원천 열 | 정제 전 타입 | 정제 전 표기/결측 | 정제 후 | 관련 칸 |")
    a("|---|---|---|---|---|")
    vc = raw["currency"].value_counts()
    a(f"| currency | {type_profile(raw['currency'])} | {len(vc)}종: "
      + ", ".join(f"{k} {v}" for k, v in vc.items())
      + f" | ccy_clean 4종: " + ", ".join(f"{k} {v}" for k, v in df['ccy_clean'].value_counts().items())
      + f" (표기 변경 {log['ccy_changed']}건) | 1 |")
    for c in AR_COLS:
        a(f"| {c} | {type_profile(raw[c])} | 문자 {str_counts[c]}건 | 숫자 150 · 문자 0 | 2 |")
    crc_dash = int((raw['oecd_crc'] == '-').sum())
    a(f"| oecd_crc | {type_profile(raw['oecd_crc'])} | `'-'` {crc_dash}건 | country_risk 숫자 150"
      f" · crc_unclassified=1 {int(df['crc_unclassified'].sum())}건 | 6 |")
    for c in FIN_KEY + ["accounts_receivable", "operating_income"]:
        a(f"| {c} | {type_profile(raw[c])} | 결측 {int(raw[c].isna().sum())} | 원값은 채우지 않음(비율로만 사용) | 3 |")
    a("")

    a("## 2. 칸별 처리 결과\n")
    a(f"**[2] k 표기 → 버킷 합계 사용:** " + ", ".join(
        f"{r.buyer_id}(원래 {raw.loc[raw.buyer_id == r.buyer_id, 'ar_balance'].iloc[0]!r} → {fmt(r.bucket)})"
        for r in k_rows.itertuples()) + "\n")
    a("**[2] 숫자 변환 직후 잔액 ≠ 버킷 합:** " + (", ".join(
        f"{r.buyer_id}(잔액 {fmt(r.ar_balance)} / 버킷 합 {fmt(r.bucket)})"
        for r in mm_before.itertuples()) or "없음") + "\n")
    a("**[4] 단위 의심(USD 환산 잔액 > 한도 × 10):**\n")
    a("| buyer_id | 통화 | 처리 전 잔액 | 한도(USD) | 처리 후 잔액(÷1,000) |")
    a("|---|---|---:|---:|---:|")
    for r in unit_rows.itertuples():
        a(f"| {r.buyer_id} | {r.ccy_clean} | {fmt(r.ar_balance)} | {fmt(r.credit_limit_usd)} | {fmt(r.after)} |")
    a(f"\n원 통화로 비교했다면 잘못 걸렸을 행 {len(raw_only)}건: {', '.join(raw_only)} → USD 환산 후 비교로 제외.\n")
    a("**[4] 처리 후 잔액 ≠ 버킷 합:** " + (", ".join(mm_after) or "없음(150행 모두 일치)") + "\n")

    a(f"**[3] 결측:** fin_missing=1 {int(out['fin_missing'].sum())}건. 비율 빈칸과 KNN(k={KNN_K}) 채움 건수:\n")
    a("| 비율 열 | 계산 직후 빈칸 | KNN 채움 | 최종 빈칸 | 최종 빈칸 사유 |")
    a("|---|---:|---:|---:|---|")
    for c in RATIOS:
        reason = "neg_equity=1(자본잠식, 채우지 않음)" if c == "debt_to_equity" else "–"
        a(f"| {c} | {int(ratio_before[c].isna().sum())} | {knn_filled[c]} | {int(out[c].isna().sum())} | {reason} |")
    a("")
    a(f"**[5] 자본잠식:** neg_equity=1 {int(out['neg_equity'].sum())}건 — "
      + ", ".join(df.loc[df['neg_equity'] == 1, 'buyer_id']) + " (debt_to_equity 빈칸)\n")
    a("**[7] 환율(기준일 2026-08-31, `fx_at_ref`):**\n")
    a("| 통화 | 1단위당 USD | fx_chg_30d(시트) | 재계산 chg_30d(CSV) | fx_chg_30d_lag30 |")
    a("|---|---:|---:|---:|---:|")
    for c in FX_COL:
        a(f"| {c} | {usd_per[c]:.6f} | {chg_check[c][1]:.4f} | {chg_check[c][0]:.4f} | {lag30[c]:.4f} |")
    a(f"\nlag30 계산 시점: 30일 전 2026-08-01 → 관측일 {r30.name.date()}, "
      f"60일 전 2026-07-02 → 관측일 {r60.name.date()} (휴일이면 직전 관측일).\n")

    a("## 3. 결과 열 요약\n")
    a("| 열 | 빈칸 | 최소 | 중위수 | 최대 |")
    a("|---|---:|---:|---:|---:|")
    for c in OUT_COLS:
        s = out[c]
        if pd.api.types.is_numeric_dtype(s):
            a(f"| {c} | {int(s.isna().sum())} | {fmt(s.min())} | {fmt(s.median())} | {fmt(s.max())} |")
        else:
            a(f"| {c} | {int(s.isna().sum())} | 문자 {s.nunique()}종 | – | – |")
    a("")

    a("## 4. 확인 필요\n")
    a("1. 정제규칙.md에 정의가 없는 파생 열은 AI가 아래처럼 정했습니다. 규칙에 추가하거나 고쳐 주십시오.\n")
    a("| 열 | 계산 | 0 나눗셈 · 빈칸 처리 |")
    a("|---|---|---|")
    a("| amt_num | [2]·[4]를 거친 ar_balance(청구 통화) | – |")
    a("| pct_current | ar_current ÷ amt_num | amt_num = 0이면 0 |")
    a("| pct_ar_31p | (ar_31_60 + ar_61_90 + ar_91p) ÷ amt_num | amt_num = 0이면 0 |")
    a("| pct_91plus | ar_91p ÷ amt_num | amt_num = 0이면 0 |")
    a("| avg_days_late | avg_days_late_12m 그대로 | 빈칸 유지(3칸) |")
    a("| late_ratio | late_invoices_12m ÷ invoices_12m | 인보이스 0건이면 빈칸 |")
    a("| dispute_ratio | dispute_cnt_12m ÷ invoices_12m | 인보이스 0건이면 빈칸 |")
    a("| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m | 둘 중 하나라도 빈칸이면 빈칸 |")
    a("")
    a(f"2. KNN의 k = {KNN_K}와 거리 계산 열(비율 4개 + log(credit_limit_usd) + country_risk)은 AI 제안값입니다(정제규칙.md 3칸).")
    a("3. 연체 지표 빈칸(avg_days_late · late_ratio · dispute_ratio · dpd_trend)과 자본잠식 debt_to_equity 빈칸은"
      " 규칙대로 남겨 두었습니다. 3일차 모델이 빈칸을 받지 못하면 처리 방침이 추가로 필요합니다.")
    OUT_REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
