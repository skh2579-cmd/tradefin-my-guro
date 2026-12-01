# 2일차 뉴스 점수 평가 — news_score_v1

- 예측: `workbench/day2/outputs/news_scored.jsonl` (100건, 규칙 `workbench/day2/prompts/news_score_v1.md`)
- 정답: `data/checkpoints/d2_news_answer.csv` (20건) · 계산: `uv run python scripts/eval_scores.py`

## 지표

| 지표 | 값 | 계산 |
|---|---|---|
| MAE | 0.40 | Σ\|예측−정답\| / n = 8 / 20 |
| ±2 이내 비율 | 100% | 20 / 20 |
| 라벨 일치율 | 95% | 19 / 20 |

## 차이가 가장 큰 2건

정렬: \|차이\| 큰 순 → 라벨 불일치 → 척도 구간 불일치 → news_id.

### N01339 (B032) — 예측 4 (high) / 정답 5 (watch) · 차이 -1

- 원문 headline: "Nilora Water & Wastewater Authority warns margins will narrow on higher input costs"
- 원문 body_short: "Management expects operating margin to fall by about 19 points this year."
- 이유: "operating margin to fall by about 19 points"의 폭을 크게 보아 3–4(뚜렷한 부정)로 올렸으나, 규칙상 '원가 상승·실적 둔화 전망'은 앵커 5 — 폭이 커도 아직 지급 지연 · 감원 같은 행동 신호는 없다.

### N01360 (B086) — 예측 8 (low) / 정답 9 (low) · 차이 -1

- 원문 headline: "Oroasta Handelsgesellschaft AG signs framework agreement with major vehicle maker"
- 원문 body_short: "The agreement covers sensor modules for three new production lines."
- 이유: 기본협약(framework agreement)을 확정 수주가 아니라고 보아 8로 낮췄으나, 정답은 '주요 완성차 · 3개 라인' 규모를 수주 소식(앵커 9–10)으로 본다.

## 건별 비교

| news_id | 예측 | 정답 | 차이 | 예측 label | 정답 label | confidence |
|---|---|---|---|---|---|---|
| N01383 | 7 | 7 | +0 | low | low | 0.85 |
| N01381 | 9 | 9 | +0 | low | low | 0.9 |
| N01374 | 2 | 2 | +0 | severe | severe | 0.8 |
| N01371 | 4 | 3 | +1 | high | high | 0.65 |
| N01361 | 7 | 8 | -1 | low | low | 0.9 |
| N01360 | 8 | 9 | -1 | low | low | 0.6 |
| N01357 | 7 | 7 | +0 | low | low | 0.6 |
| N01356 | 7 | 8 | -1 | low | low | 0.8 |
| N01354 | 0 | 0 | +0 | severe | severe | 0.9 |
| N01351 | 9 | 9 | +0 | low | low | 0.75 |
| N01347 | 9 | 10 | -1 | low | low | 0.8 |
| N01343 | 5 | 5 | +0 | watch | watch | 0.7 |
| N01339 | 4 | 5 | -1 | high ✗ | watch | 0.55 |
| N01334 | 5 | 5 | +0 | watch | watch | 0.75 |
| N01327 | 7 | 7 | +0 | low | low | 0.6 |
| N01321 | 7 | 8 | -1 | low | low | 0.9 |
| N01311 | 0 | 0 | +0 | severe | severe | 0.9 |
| N01312 | 7 | 7 | +0 | low | low | 0.6 |
| N01314 | 4 | 3 | +1 | high | high | 0.55 |
| N01295 | 7 | 7 | +0 | low | low | 0.6 |
