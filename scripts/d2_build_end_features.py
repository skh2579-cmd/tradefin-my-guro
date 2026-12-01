"""2일차 마무리 피처 표 — d2_end_features.csv (150행 × 32열).

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/d2_build_end_features.py

입력
  workbench/day2/outputs/d2_buyers_clean.csv   실습 A 결과(buyer_id … fx_chg_30d_lag30, late_30d) — LEFT JOIN 기준 150행
  workbench/day2/outputs/news_scored.jsonl     뉴스 점수(news_score_v1)
  data/checkpoints/d2_news.csv                 원문 뉴스(창 안의 기사가 모두 채점됐는지 확인용)
  data/checkpoints/d2_start.xlsx               buyer_features_raw(ref_date = 2026-08-31 행만) · fx_at_ref(기준일 환율)

계산
  창          : (2026-08-01, 2026-08-31]  → 2026-08-01 < date ≤ 2026-08-31
  news_cnt_30d        = 창 안 기사 수
  news_sent_0_10_30d  = 창 안 news_sent_0_10 평균 (기사 없으면 5)
  news_sent_min_30d   = 창 안 news_sent_0_10 최솟값 (기사 없으면 5 — 평균과 같은 중립값)
  news_risk_30d       = 10 − news_sent_0_10_30d
  no_news_flag        = 창 안 기사 0건이면 1, 아니면 0
  overdue_usd         = overdue_amount × (통화 KRW 환율 ÷ 단위) ÷ USD KRW 환율   (기준일 2026-08-31 · JPY는 100엔 단위)
  cum_dpd_days        = buyer_features_raw 값 그대로
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
DAY2 = REPO / "workbench" / "day2" / "outputs"
CLEAN = DAY2 / "d2_buyers_clean.csv"
SCORES = DAY2 / "news_scored.jsonl"
NEWS = REPO / "data" / "checkpoints" / "d2_news.csv"
START = REPO / "data" / "checkpoints" / "d2_start.xlsx"
OUT = DAY2 / "d2_end_features.csv"

REF = pd.Timestamp("2026-08-31")
WIN_START = pd.Timestamp("2026-08-01")      # 열린 끝(제외)
NO_NEWS_SENT = 5
# fx_at_ref 의 ccy 이름 → overdue_ccy 이름, 환율 단위(몇 통화당 원화인가)
FX_UNIT = {"USD": ("USD", 1), "EUR": ("EUR", 1), "CNY": ("CNY", 1), "JPY100": ("JPY", 100)}

NEWS_COLS = ["news_cnt_30d", "news_sent_0_10_30d", "news_sent_min_30d", "news_risk_30d", "no_news_flag"]


def in_window(d: pd.Series) -> pd.Series:
    return (d > WIN_START) & (d <= REF)


def news_features(buyers: pd.Series) -> pd.DataFrame:
    s = pd.DataFrame([json.loads(l) for l in SCORES.read_text(encoding="utf-8").splitlines()])
    s["date"] = pd.to_datetime(s["date"])
    win = s[in_window(s["date"])]

    # 검사: 창 안 9월 기사 0건 · 원문 CSV의 창 안 기사가 모두 채점됨
    sept = int((win["date"] >= "2026-09-01").sum())
    assert sept == 0, f"창 안에 9월 기사가 {sept}건 있습니다"
    raw = pd.read_csv(NEWS, encoding="utf-8-sig", parse_dates=["date"])
    raw_win = set(raw.loc[in_window(raw["date"]), "news_id"])
    missing = raw_win - set(win["news_id"])
    assert not missing, f"창 안 기사 중 채점되지 않은 것: {sorted(missing)}"
    print(f"[검사] 창 안 기사 {len(win)}건 (원문 {len(raw_win)}건 모두 채점) · 9월 기사 {sept}건")

    g = win.groupby("buyer_id")["news_sent_0_10"].agg(news_cnt_30d="count", news_sent_0_10_30d="mean",
                                                      news_sent_min_30d="min")
    f = pd.DataFrame({"buyer_id": buyers}).merge(g, on="buyer_id", how="left")
    f["no_news_flag"] = f["news_cnt_30d"].isna().astype(int)
    f["news_cnt_30d"] = f["news_cnt_30d"].fillna(0).astype(int)
    f["news_sent_0_10_30d"] = f["news_sent_0_10_30d"].fillna(NO_NEWS_SENT)
    f["news_sent_min_30d"] = f["news_sent_min_30d"].fillna(NO_NEWS_SENT).astype(int)
    f["news_risk_30d"] = 10 - f["news_sent_0_10_30d"]
    return f[["buyer_id"] + NEWS_COLS]


def overdue_features() -> pd.DataFrame:
    raw = pd.read_excel(START, sheet_name="buyer_features_raw")
    raw = raw[pd.to_datetime(raw["ref_date"]) == REF]
    assert len(raw) == 150 and raw["buyer_id"].is_unique, "buyer_features_raw 08-31 행이 150개 · 고유가 아닙니다"

    fx = pd.read_excel(START, sheet_name="fx_at_ref")
    fx = fx[pd.to_datetime(fx["ref_date"]) == REF]
    krw_per_1 = {FX_UNIT[c][0]: k / FX_UNIT[c][1] for c, k in zip(fx["ccy"], fx["krw_close"])}
    usd = krw_per_1["USD"]
    unknown = set(raw["overdue_ccy"]) - set(krw_per_1)
    assert not unknown, f"기준일 환율이 없는 통화: {unknown}"
    print("[환율] 2026-08-31 KRW/1단위: " + ", ".join(f"{c} {v:,.4f}" for c, v in krw_per_1.items()))

    raw["overdue_usd"] = (raw["overdue_amount"] * raw["overdue_ccy"].map(krw_per_1) / usd).round(2)
    return raw[["buyer_id", "overdue_usd", "cum_dpd_days"]]


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    clean = pd.read_csv(CLEAN)
    base_cols = list(clean.columns[:clean.columns.get_loc("fx_chg_30d_lag30") + 1])   # buyer_id … fx_chg_30d_lag30

    out = (clean[base_cols]
           .merge(overdue_features(), on="buyer_id", how="left", validate="one_to_one")
           .merge(news_features(clean["buyer_id"]), on="buyer_id", how="left", validate="one_to_one")
           .merge(clean[["buyer_id", "late_30d"]], on="buyer_id", how="left", validate="one_to_one"))

    # 검사: 150행 · ID 중복 없음 · 32열 · 첫 열/끝 열 · 붙인 열에 빈 값 없음
    assert len(out) == 150, f"행 수 {len(out)} ≠ 150"
    assert out["buyer_id"].is_unique, f"buyer_id 중복 {out['buyer_id'].duplicated().sum()}건"
    assert out.shape[1] == 32, f"열 수 {out.shape[1]} ≠ 32"
    assert out.columns[0] == "buyer_id" and out.columns[-1] == "late_30d", "첫 열/끝 열이 다릅니다"
    added = ["overdue_usd", "cum_dpd_days"] + NEWS_COLS
    assert not out[added].isna().any().any(), f"빈 값: {out[added].isna().sum()[lambda x: x > 0].to_dict()}"
    print(f"[검사] {len(out)}행 × {out.shape[1]}열 · buyer_id 중복 0 · 뉴스 있는 바이어 {int((out.no_news_flag == 0).sum())} · "
          f"뉴스 없는 바이어 {int(out.no_news_flag.sum())}")

    out.to_csv(OUT, index=False, encoding="utf-8")
    print(f"작성: {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
