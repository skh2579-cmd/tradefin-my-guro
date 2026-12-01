"""뉴스 점수 결과(news_scored.jsonl) 검사 — workbench/day2/prompts/news_score_v1.md 규칙 기준.

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/validate_scores.py
    uv run python scripts/validate_scores.py --scores 경로.jsonl --news 경로.csv --rows 100

검사 항목
  1. 줄 수가 --rows(기본 100)와 같은가
  2. 각 줄이 JSON이고 news_id가 원문 CSV에 있는가
  3. news_sent_0_10 이 0–10 정수인가 (true/false · 3.0 같은 값은 위반)
  4. label 이 점수 대역과 맞는가: 0–2 severe, 3–4 high, 5 watch, 6–10 low
  5. evidence 가 원문 headline 또는 body_short 안에 글자 그대로 있는가

위반이 있으면 줄 번호 · news_id · 사유를 출력하고 종료 코드 1, 없으면 0.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_SCORES = REPO / "workbench" / "day2" / "outputs" / "news_scored.jsonl"
DEFAULT_NEWS = REPO / "data" / "checkpoints" / "d2_news.csv"


def band(score: int) -> str:
    if score <= 2:
        return "severe"
    if score <= 4:
        return "high"
    if score == 5:
        return "watch"
    return "low"


def load_news(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:   # 원본 CSV는 BOM이 있다
        return {r["news_id"]: r for r in csv.DictReader(f)}


def check(scores_path: Path, news_path: Path, rows: int) -> list[str]:
    news = load_news(news_path)
    lines = scores_path.read_text(encoding="utf-8").splitlines()
    problems: list[str] = []
    if len(lines) != rows:
        problems.append(f"[전체] 줄 수 {len(lines)} ≠ 기대 {rows}")

    for no, line in enumerate(lines, start=1):
        def bad(msg: str, nid: str = "?") -> None:
            problems.append(f"[{no}행] {nid}: {msg}")

        try:
            o = json.loads(line)
        except json.JSONDecodeError as e:
            bad(f"JSON 아님 ({e.msg})")
            continue
        nid = str(o.get("news_id", "?"))
        src = news.get(nid)
        if src is None:
            bad("원문 CSV에 없는 news_id", nid)
            continue

        score = o.get("news_sent_0_10")
        score_ok = isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= 10
        if not score_ok:
            bad(f"점수가 0–10 정수가 아님 ({score!r})", nid)
        elif o.get("label") != band(score):
            bad(f"라벨 불일치: 점수 {score} → {band(score)} 이어야 하는데 {o.get('label')!r}", nid)

        ev = o.get("evidence")
        if not isinstance(ev, str) or not ev.strip():
            bad("evidence 비어 있음", nid)
        elif ev not in src["headline"] and ev not in src["body_short"]:
            bad(f"evidence가 원문에 그대로 없음 ({ev!r})", nid)
    return problems


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 터미널 한글
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="news_scored.jsonl 검사")
    ap.add_argument("--scores", type=Path, default=DEFAULT_SCORES)
    ap.add_argument("--news", type=Path, default=DEFAULT_NEWS)
    ap.add_argument("--rows", type=int, default=100)
    args = ap.parse_args()

    problems = check(args.scores, args.news, args.rows)
    for p in problems:
        print(p)
    print(f"검사: {args.scores.relative_to(REPO) if args.scores.is_relative_to(REPO) else args.scores} · 위반 {len(problems)}건")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
