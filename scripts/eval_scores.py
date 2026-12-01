"""뉴스 점수(news_scored.jsonl)를 정답(d2_news_answer.csv)과 비교해 eval.md를 쓴다.

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/eval_scores.py            # 지표 계산 + workbench/day2/outputs/eval.md 작성
    uv run python scripts/eval_scores.py --print    # 파일을 쓰지 않고 지표 · 차이 순위만 출력

지표 (정답이 있는 news_id만, n = 정답 건수)
  MAE        = Σ|예측 − 정답| / n
  ±2 이내    = (|예측 − 정답| ≤ 2 인 건수) / n
  라벨 일치율 = (예측 label == label_true 인 건수) / n

차이 큰 순서: |예측 − 정답| 내림차순 → 라벨 불일치 먼저 → 척도 구간(0 · 1–2 · 3–4 · 5 · 6–8 · 9–10) 불일치 먼저 → news_id.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCORES = REPO / "workbench" / "day2" / "outputs" / "news_scored.jsonl"
ANSWER = REPO / "data" / "checkpoints" / "d2_news_answer.csv"
NEWS = REPO / "data" / "checkpoints" / "d2_news.csv"
OUT = REPO / "workbench" / "day2" / "outputs" / "eval.md"
TOP_N = 2

# 차이 큰 건의 이유 — 사람이(검토자가) 원문을 읽고 적은 한 줄. 결과가 바뀌면 여기를 고친다.
REASONS = {
    "N01339": "\"operating margin to fall by about 19 points\"의 폭을 크게 보아 3–4(뚜렷한 부정)로 올렸으나, 규칙상 '원가 상승·실적 둔화 전망'은 앵커 5 — 폭이 커도 아직 지급 지연 · 감원 같은 행동 신호는 없다.",
    "N01360": "기본협약(framework agreement)을 확정 수주가 아니라고 보아 8로 낮췄으나, 정답은 '주요 완성차 · 3개 라인' 규모를 수주 소식(앵커 9–10)으로 본다.",
}


def band_label(s: int) -> str:
    return "severe" if s <= 2 else "high" if s <= 4 else "watch" if s == 5 else "low"


def anchor(s: int) -> str:
    return "0" if s == 0 else "1–2" if s <= 2 else "3–4" if s <= 4 else "5" if s == 5 else "6–8" if s <= 8 else "9–10"


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def evaluate():
    pred = {o["news_id"]: o for o in map(json.loads, SCORES.read_text(encoding="utf-8").splitlines())}
    news = {r["news_id"]: r for r in read_csv(NEWS)}
    rows = []
    for a in read_csv(ANSWER):
        nid = a["news_id"]
        if nid not in pred:
            raise SystemExit(f"예측에 없는 정답 news_id: {nid}")
        p, t = pred[nid]["news_sent_0_10"], int(a["news_sent_0_10_true"])
        rows.append({
            "news_id": nid, "buyer_id": pred[nid]["buyer_id"], "pred": p, "true": t, "diff": p - t,
            "label": pred[nid]["label"], "label_true": a["label_true"],
            "conf": pred[nid]["confidence"], "evidence": pred[nid]["evidence"],
            "headline": news[nid]["headline"], "body": news[nid]["body_short"],
        })
    n = len(rows)
    m = {
        "n": n,
        "abs_sum": sum(abs(r["diff"]) for r in rows),
        "within2": sum(abs(r["diff"]) <= 2 for r in rows),
        "label_hit": sum(r["label"] == r["label_true"] for r in rows),
    }
    m["mae"] = m["abs_sum"] / n
    ranked = sorted(rows, key=lambda r: (-abs(r["diff"]), r["label"] == r["label_true"],
                                         anchor(r["pred"]) == anchor(r["true"]), r["news_id"]))
    return rows, m, ranked


def write_md(rows, m, ranked) -> str:
    n = m["n"]
    pct = lambda k: f"{m[k] / n:.0%}"
    L = [
        "# 2일차 뉴스 점수 평가 — news_score_v1",
        "",
        f"- 예측: `workbench/day2/outputs/news_scored.jsonl` (100건, 규칙 `workbench/day2/prompts/news_score_v1.md`)",
        f"- 정답: `data/checkpoints/d2_news_answer.csv` ({n}건) · 계산: `uv run python scripts/eval_scores.py`",
        "",
        "## 지표",
        "",
        "| 지표 | 값 | 계산 |",
        "|---|---|---|",
        f"| MAE | {m['mae']:.2f} | Σ\\|예측−정답\\| / n = {m['abs_sum']} / {n} |",
        f"| ±2 이내 비율 | {pct('within2')} | {m['within2']} / {n} |",
        f"| 라벨 일치율 | {pct('label_hit')} | {m['label_hit']} / {n} |",
        "",
        f"## 차이가 가장 큰 {TOP_N}건",
        "",
        "정렬: \\|차이\\| 큰 순 → 라벨 불일치 → 척도 구간 불일치 → news_id.",
        "",
    ]
    for r in ranked[:TOP_N]:
        L += [
            f"### {r['news_id']} ({r['buyer_id']}) — 예측 {r['pred']} ({r['label']}) / 정답 {r['true']} ({r['label_true']}) · 차이 {r['diff']:+d}",
            "",
            f"- 원문 headline: \"{r['headline']}\"",
            f"- 원문 body_short: \"{r['body']}\"",
            f"- 이유: {REASONS.get(r['news_id'], '확인 필요')}",
            "",
        ]
    L += [
        "## 건별 비교",
        "",
        "| news_id | 예측 | 정답 | 차이 | 예측 label | 정답 label | confidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        mark = "" if r["label"] == r["label_true"] else " ✗"
        L.append(f"| {r['news_id']} | {r['pred']} | {r['true']} | {r['diff']:+d} | {r['label']}{mark} | {r['label_true']} | {r['conf']} |")
    return "\n".join(L) + "\n"


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", action="store_true", help="파일을 쓰지 않고 출력만")
    args = ap.parse_args()
    rows, m, ranked = evaluate()
    print(f"n={m['n']}  MAE={m['mae']:.2f} ({m['abs_sum']}/{m['n']})  ±2이내={m['within2']}/{m['n']}  라벨일치={m['label_hit']}/{m['n']}")
    for r in ranked[:5]:
        print(f"  {r['news_id']} 예측 {r['pred']}({r['label']}) 정답 {r['true']}({r['label_true']}) 차이 {r['diff']:+d} 구간 {anchor(r['pred'])}/{anchor(r['true'])}")
    if not args.print:
        OUT.write_text(write_md(rows, m, ranked), encoding="utf-8")
        print(f"작성: {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
