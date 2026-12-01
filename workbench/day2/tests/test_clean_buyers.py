"""2일차: scripts/clean_buyers.py 결과(d2_buyers_clean.csv) 검증.

실행(저장소 맨 위 폴더에서):
    uv run python scripts/clean_buyers.py
    uv run pytest workbench/day2/tests -q
"""
from pathlib import Path

import pandas as pd
import pytest

CSV = Path("workbench/day2/outputs/d2_buyers_clean.csv")


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    assert CSV.exists(), f"{CSV} 없음 — 먼저 scripts/clean_buyers.py를 실행"
    return pd.read_csv(CSV, encoding="utf-8-sig")


def test_row_count(df):
    assert len(df) == 150


def test_buyer_id_unique_and_first(df):
    assert df.columns[0] == "buyer_id"
    assert df["buyer_id"].notna().all()
    assert df["buyer_id"].is_unique


def test_currency_four_kinds(df):
    # 정제규칙 1칸: USD·EUR·CNY·JPY 4종만
    assert set(df["ccy_clean"]) == {"USD", "EUR", "CNY", "JPY"}
    assert df["ccy_clean"].notna().all()


@pytest.mark.parametrize("col", ["amt_num", "ar_balance_usd"])
def test_amount_non_negative(df, col):
    # 정제규칙 2칸: 모두 숫자로 변환되어 빈칸 없이 0 이상
    s = df[col]
    assert pd.api.types.is_numeric_dtype(s)
    assert s.notna().all()
    assert (s >= 0).all(), df.loc[s < 0, ["buyer_id", col]].to_dict("records")


def test_b072_unit_flag(df):
    # 정제규칙 4칸: B072는 8,320,000(EUR) → ÷1,000 = 8,320, 플래그 1
    row = df.set_index("buyer_id").loc["B072"]
    assert row["unit_flag"] == 1
    assert row["amt_num"] == pytest.approx(8320)


def test_unit_flag_only_b072(df):
    # USD 환산 후 비교이므로 엔화·위안화 행은 걸리지 않아야 한다
    assert df.loc[df["unit_flag"] == 1, "buyer_id"].tolist() == ["B072"]
