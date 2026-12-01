# 2일차: buyers 정제 전·후 비교(dq_report)

- 입력: `data/checkpoints/d2_start.xlsx` → `buyers`(읽기만) · `data/checkpoints/fx_krw_daily.csv`
- 규칙: `workbench/day2/rules/정제규칙.md` 1–7칸 · 코드: `scripts/clean_buyers.py`
- 출력: `workbench/day2/outputs/d2_buyers_clean.csv` — 150행 × 25열 (첫 열 buyer_id, 마지막 열 late_30d)
- 이 보고서의 숫자는 모두 위 스크립트가 실행 시 계산해 쓴 값입니다.

## 1. 원천 열 전·후 비교

| 원천 열 | 정제 전 타입 | 정제 전 표기/결측 | 정제 후 | 관련 칸 |
|---|---|---|---|---|
| currency | 문자 150 | 9종: USD 81, EUR 18, US$ 15, usd 14, JPY 8, CNY 5, euro 5, RMB 2, yen 2 | ccy_clean 4종: USD 110, EUR 23, JPY 10, CNY 7 (표기 변경 38건) | 1 |
| ar_balance | 숫자 141 · 문자 9 | 문자 9건 | 숫자 150 · 문자 0 | 2 |
| ar_current | 숫자 148 · 문자 2 | 문자 2건 | 숫자 150 · 문자 0 | 2 |
| ar_1_30 | 숫자 148 · 문자 2 | 문자 2건 | 숫자 150 · 문자 0 | 2 |
| ar_31_60 | 숫자 150 | 문자 0건 | 숫자 150 · 문자 0 | 2 |
| ar_61_90 | 숫자 150 | 문자 0건 | 숫자 150 · 문자 0 | 2 |
| ar_91p | 숫자 150 | 문자 0건 | 숫자 150 · 문자 0 | 2 |
| oecd_crc | 숫자 93 · 문자 57 | `'-'` 57건 | country_risk 숫자 150 · crc_unclassified=1 57건 | 6 |
| current_assets | 숫자 132 · 빈칸 18 | 결측 18 | 원값은 채우지 않음(비율로만 사용) | 3 |
| current_liabilities | 숫자 111 · 빈칸 39 | 결측 39 | 원값은 채우지 않음(비율로만 사용) | 3 |
| total_liabilities | 숫자 132 · 빈칸 18 | 결측 18 | 원값은 채우지 않음(비율로만 사용) | 3 |
| equity | 숫자 116 · 빈칸 34 | 결측 34 | 원값은 채우지 않음(비율로만 사용) | 3 |
| revenue | 숫자 132 · 빈칸 18 | 결측 18 | 원값은 채우지 않음(비율로만 사용) | 3 |
| accounts_receivable | 숫자 111 · 빈칸 39 | 결측 39 | 원값은 채우지 않음(비율로만 사용) | 3 |
| operating_income | 숫자 113 · 빈칸 37 | 결측 37 | 원값은 채우지 않음(비율로만 사용) | 3 |

## 2. 칸별 처리 결과

**[2] k 표기 → 버킷 합계 사용:** B141(원래 '47.0k' → 47,030)

**[2] 숫자 변환 직후 잔액 ≠ 버킷 합:** B072(잔액 8,320,000 / 버킷 합 8,320)

**[4] 단위 의심(USD 환산 잔액 > 한도 × 10):**

| buyer_id | 통화 | 처리 전 잔액 | 한도(USD) | 처리 후 잔액(÷1,000) |
|---|---|---:|---:|---:|
| B072 | EUR | 8,320,000 | 10,000 | 8,320 |

원 통화로 비교했다면 잘못 걸렸을 행 11건: B021, B028, B079, B080, B081, B082, B105, B113, B114, B120, B124 → USD 환산 후 비교로 제외.

**[4] 처리 후 잔액 ≠ 버킷 합:** 없음(150행 모두 일치)

**[3] 결측:** fin_missing=1 47건. 비율 빈칸과 KNN(k=5) 채움 건수:

| 비율 열 | 계산 직후 빈칸 | KNN 채움 | 최종 빈칸 | 최종 빈칸 사유 |
|---|---:|---:|---:|---|
| current_ratio | 39 | 39 | 0 | – |
| debt_to_equity | 36 | 34 | 2 | neg_equity=1(자본잠식, 채우지 않음) |
| dso_buyer | 39 | 39 | 0 | – |
| op_margin | 37 | 37 | 0 | – |

**[5] 자본잠식:** neg_equity=1 2건 — B013, B048 (debt_to_equity 빈칸)

**[7] 환율(기준일 2026-08-31, `fx_at_ref`):**

| 통화 | 1단위당 USD | fx_chg_30d(시트) | 재계산 chg_30d(CSV) | fx_chg_30d_lag30 |
|---|---:|---:|---:|---:|
| USD | 1.000000 | -0.0477 | -0.0477 | -0.0658 |
| EUR | 1.161703 | -0.0396 | -0.0396 | -0.0600 |
| CNY | 0.148818 | -0.0433 | -0.0433 | -0.0606 |
| JPY | 0.006260 | -0.0512 | -0.0512 | -0.0556 |

lag30 계산 시점: 30일 전 2026-08-01 → 관측일 2026-07-31, 60일 전 2026-07-02 → 관측일 2026-07-02 (휴일이면 직전 관측일).

## 3. 결과 열 요약

| 열 | 빈칸 | 최소 | 중위수 | 최대 |
|---|---:|---:|---:|---:|
| buyer_id | 0 | 문자 150종 | – | – |
| payment_method | 0 | 문자 7종 | – | – |
| ccy_clean | 0 | 문자 4종 | – | – |
| amt_num | 0 | 0 | 9,625 | 32,072,000 |
| ar_balance_usd | 0 | 0 | 9,328.4750 | 232,944.6700 |
| pct_current | 0 | 0 | 0.9689 | 1 |
| pct_ar_31p | 0 | 0 | 0 | 1 |
| pct_91plus | 0 | 0 | 0 | 1 |
| max_dpd | 0 | 0 | 0 | 351 |
| avg_days_late | 11 | 0 | 7 | 304 |
| late_ratio | 11 | 0 | 0.1818 | 1 |
| dpd_trend | 55 | -35 | 0 | 58 |
| dispute_ratio | 11 | 0 | 0.1429 | 1 |
| current_ratio | 0 | 0.3600 | 1.3958 | 2.5861 |
| debt_to_equity | 2 | 0.2695 | 1.6626 | 10.4589 |
| dso_buyer | 0 | 30.3081 | 69.8961 | 146.8463 |
| op_margin | 0 | -0.2487 | 0.0613 | 0.1740 |
| fin_missing | 0 | 0 | 0 | 1 |
| neg_equity | 0 | 0 | 0 | 1 |
| country_risk | 0 | 0 | 2 | 6 |
| crc_unclassified | 0 | 0 | 0 | 1 |
| unit_flag | 0 | 0 | 0 | 1 |
| fx_chg_30d | 0 | -0.0512 | -0.0477 | -0.0396 |
| fx_chg_30d_lag30 | 0 | -0.0658 | -0.0658 | -0.0556 |
| late_30d | 0 | 0 | 0 | 1 |

## 4. 확인 필요

1. 정제규칙.md에 정의가 없는 파생 열은 AI가 아래처럼 정했습니다. 규칙에 추가하거나 고쳐 주십시오.

| 열 | 계산 | 0 나눗셈 · 빈칸 처리 |
|---|---|---|
| amt_num | [2]·[4]를 거친 ar_balance(청구 통화) | – |
| pct_current | ar_current ÷ amt_num | amt_num = 0이면 0 |
| pct_ar_31p | (ar_31_60 + ar_61_90 + ar_91p) ÷ amt_num | amt_num = 0이면 0 |
| pct_91plus | ar_91p ÷ amt_num | amt_num = 0이면 0 |
| avg_days_late | avg_days_late_12m 그대로 | 빈칸 유지(3칸) |
| late_ratio | late_invoices_12m ÷ invoices_12m | 인보이스 0건이면 빈칸 |
| dispute_ratio | dispute_cnt_12m ÷ invoices_12m | 인보이스 0건이면 빈칸 |
| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m | 둘 중 하나라도 빈칸이면 빈칸 |

2. KNN의 k = 5와 거리 계산 열(비율 4개 + log(credit_limit_usd) + country_risk)은 AI 제안값입니다(정제규칙.md 3칸).
3. 연체 지표 빈칸(avg_days_late · late_ratio · dispute_ratio · dpd_trend)과 자본잠식 debt_to_equity 빈칸은 규칙대로 남겨 두었습니다. 3일차 모델이 빈칸을 받지 못하면 처리 방침이 추가로 필요합니다.
