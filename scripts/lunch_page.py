"""실습 C — 한빛식당 밥 예보 페이지(hanbit_lunch.html)를 계산해서 쓴다.

지금 구역: 머리 · 구역 1 '영양사님 감 검증' (안내서 「5. 감 검증」 · 「6. 페이지 규칙」)
입력: workbench/day3/outputs/lunch_clean.csv · labs/day3/lab-c/nutritionist_memo.md (읽기만)
출력: workbench/day3/outputs/hanbit_lunch.html (손으로 고치지 않는다 — 같은 입력이면 같은 페이지)
실행: uv run python scripts/lunch_page.py
"""

import html
import json
import re
from pathlib import Path

import pandas as pd

CLEAN = Path("workbench/day3/outputs/lunch_clean.csv")
MEMO = Path("labs/day3/lab-c/nutritionist_memo.md")
OUT = Path("workbench/day3/outputs/hanbit_lunch.html")

THRESHOLD = 2.0  # 100명당 2명 이상 차이 = '차이 있음'(사람이 정한 선)
ACCENT = "#0f766e"
WARN = "#c2410c"
GRAY = "#9ca3af"


# ---------- 데이터 ----------
def load_clean() -> pd.DataFrame:
    df = pd.read_csv(CLEAN, encoding="utf-8-sig", dtype={"행사": str, "비고": str})
    df["행사"] = df["행사"].fillna("")
    df["per100"] = df["식수"] / df["출근예정"] * 100
    return df


def load_beliefs() -> list[str]:
    """메모의 '제가 믿는 다섯 가지' 글을 그대로 가져온다(굵은 표시만 뗌)."""
    text = MEMO.read_text(encoding="utf-8")
    sec = text.split("## 제가 믿는 다섯 가지", 1)[1].split("##", 1)[0]
    items = re.findall(r"^\d+\.\s+(.+)$", sec, flags=re.M)
    return [i.replace("**", "").strip() for i in items]


def r1(x: float) -> float:
    return round(float(x), 1)


# ---------- 계산 · 판정 ----------
def judge_pair(expected_high: float, expected_low: float) -> str:
    """믿음대로라면 expected_high > expected_low. 차이는 화면에 보이는 소수 1자리 값으로 판정."""
    diff = r1(expected_high) - r1(expected_low)
    if diff >= THRESHOLD:
        return "맞음"
    if diff <= -THRESHOLD:
        return "틀림"
    return "반만"


def pair_card(no, belief, label_a, sa, label_b, sb, verdict_fn, note=""):
    a, b = r1(sa.mean()), r1(sb.mean())
    return {
        "no": no, "belief": belief,
        "bars": [{"label": label_a, "value": a, "n": int(len(sa))},
                 {"label": label_b, "value": b, "n": int(len(sb))}],
        "verdict": verdict_fn(a, b), "diff": r1(a - b), "note": note,
    }


def build_belief_cards(df: pd.DataFrame, beliefs: list[str]) -> list[dict]:
    base = df[(df["행사"] == "") & (df["월급날"] == 0)]  # 행사 없고 월급날 아닌 날만
    cards = []

    # 믿음 1 비 vs 맑음 — 비가 많아야 맞음
    cards.append(pair_card(1, beliefs[0], "비", base.loc[base["날씨"] == "비", "per100"],
                           "맑음", base.loc[base["날씨"] == "맑음", "per100"],
                           lambda a, b: judge_pair(a, b)))

    # 믿음 2 금 vs 월–목 — 금이 적어야 맞음
    cards.append(pair_card(2, beliefs[1], "금요일", base.loc[base["요일"] == "금", "per100"],
                           "월–목", base.loc[base["요일"].isin(list("월화수목")), "per100"],
                           lambda a, b: judge_pair(b, a)))

    # 믿음 3 메뉴별(높은 순)
    menu = base.groupby("메인메뉴")["per100"].agg(["mean", "size"])
    menu["mean"] = menu["mean"].map(r1)
    menu = menu.sort_values(["mean", "size"], ascending=[False, False])
    top_name, top_val = menu.index[0], menu["mean"].iloc[0]
    don = menu.loc["돈가스", "mean"] if "돈가스" in menu.index else None
    if don is None:
        v3, note3 = "틀림", "돈가스 기록 없음"
    elif top_name == "돈가스":
        second = menu["mean"].iloc[1]
        v3 = "맞음" if r1(don - second) >= THRESHOLD else "반만"
        note3 = f"돈가스 1등 · 2등 {menu.index[1]}보다 {r1(don - second)}명 많음"
    else:
        gap = r1(top_val - don)
        rank = list(menu.index).index("돈가스") + 1
        v3 = "반만" if gap < THRESHOLD else "틀림"
        note3 = f"돈가스 {rank}등 · 1등 {top_name}보다 {gap}명 적음"
    cards.append({
        "no": 3, "belief": beliefs[2],
        "bars": [{"label": k, "value": float(v), "n": int(n)} for k, v, n in
                 zip(menu.index, menu["mean"], menu["size"])],
        "verdict": v3, "diff": None, "note": note3, "highlight": "돈가스",
    })

    # 믿음 4 31도 이상 vs 25–31도 — 더우면 적어야 맞음
    t = base["최고기온"]
    hot, warm = base.loc[t >= 31, "per100"], base.loc[(t >= 25) & (t < 31), "per100"]
    cards.append(pair_card(4, beliefs[3], "31도 이상", hot, "25–31도", warm,
                           lambda a, b: judge_pair(b, a), note=f"31도 이상인 날 {len(hot)}일"))

    # 믿음 5 월 vs 화–목 — 월이 적어야 맞음
    cards.append(pair_card(5, beliefs[4], "월요일", base.loc[base["요일"] == "월", "per100"],
                           "화–목", base.loc[base["요일"].isin(list("화수목")), "per100"],
                           lambda a, b: judge_pair(b, a)))

    # 메모에 없던 규칙: 월급날(모두) vs 보통 날
    pay = df.loc[df["월급날"] == 1, "per100"]
    c = pair_card("+", "월급날에는 오는 사람이 달라질까?", "월급날", pay, "보통 날", base["per100"],
                  lambda a, b: "차이 있음" if abs(r1(a) - r1(b)) >= THRESHOLD else "차이 작음")
    c["extra"] = True
    cards.append(c)
    return cards


# ---------- 화면 ----------
BADGE_CLASS = {"맞음": "ok", "반만": "half", "틀림": "bad", "차이 있음": "ok", "차이 작음": "half"}


def e(x) -> str:
    return html.escape(str(x))


def card_html(c: dict, idx: int) -> str:
    if c.get("extra"):
        head = '<p class="tag">메모에 없던 규칙</p>'
    else:
        head = f'<p class="tag">믿음 {c["no"]}</p>'
    if c["no"] == 3:
        nums = f'<p class="nums">{e(c["note"])}</p>'
        height = max(160, 26 * len(c["bars"]) + 30)
    else:
        a, b = c["bars"]
        nums = (f'<p class="nums"><b>{e(a["label"])}</b> {a["value"]:.1f}명 '
                f'<span class="muted">({a["n"]}일)</span> · <b>{e(b["label"])}</b> {b["value"]:.1f}명 '
                f'<span class="muted">({b["n"]}일)</span></p>'
                f'<p class="muted">차이 {c["diff"]:+.1f}명'
                + (f' · {e(c["note"])}' if c["note"] else "") + "</p>")
        height = 110
    return f"""
    <article class="card">
      <div class="card-top">{head}<span class="badge {BADGE_CLASS[c["verdict"]]}">{e(c["verdict"])}</span></div>
      <h3>{e(c["belief"])}</h3>
      {nums}
      <div class="chart" style="height:{height}px"><canvas id="chart{idx}" aria-label="{e(c["belief"])} 막대 그래프"></canvas></div>
    </article>"""


def render(df: pd.DataFrame, cards: list[dict]) -> str:
    period = f"{df['날짜'].min()} – {df['날짜'].max()}"
    data = {"accent": ACCENT, "gray": GRAY, "cards": cards}
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    cards_html = "".join(card_html(c, i) for i, c in enumerate(cards))
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>한빛식당 밥 예보</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
  :root {{ --accent: {ACCENT}; --warn: {WARN}; --gray: #6b7280; --line: #e5e7eb; --bg: #f5f6f7; }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; }}
  body {{ font-family: 'Noto Sans KR', sans-serif; background: var(--bg); color: #1f2937;
         font-size: 16px; line-height: 1.6; word-break: keep-all; overflow-wrap: break-word; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 24px 16px 48px; }}
  header {{ background: #fff; border-bottom: 3px solid var(--accent); }}
  header .wrap {{ padding-bottom: 20px; }}
  h1 {{ margin: 0 0 4px; font-size: 28px; }}
  .lead {{ margin: 0; color: var(--gray); font-size: 15px; }}
  section h2 {{ font-size: 22px; margin: 8px 0 4px; }}
  section .intro {{ margin: 0 0 16px; color: var(--gray); font-size: 15px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); gap: 16px; }}
  .card {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 16px; min-width: 0; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .tag {{ margin: 0; font-size: 14px; color: var(--gray); font-weight: 500; }}
  .card h3 {{ font-size: 17px; margin: 6px 0 8px; }}
  .nums {{ margin: 0; font-size: 15px; }}
  .muted {{ color: var(--gray); font-size: 14px; margin: 0; }}
  .badge {{ font-size: 14px; font-weight: 700; padding: 2px 12px; border-radius: 999px; color: #fff; white-space: nowrap; }}
  .badge.ok {{ background: var(--accent); }}
  .badge.half {{ background: #9ca3af; }}
  .badge.bad {{ background: var(--warn); }}
  .chart {{ position: relative; width: 100%; margin-top: 10px; }}
</style>
</head>
<body>
<header>
  <div class="wrap">
    <h1>한빛식당 밥 예보</h1>
    <p class="lead">(가상) 한빛정밀(주) 본사 구내식당 · 기록 기간 {e(period)} · 만든 사람 총무팀 최 대리(가상)</p>
  </div>
</header>
<main class="wrap">
  <section id="belief">
    <h2>영양사님 감 검증</h2>
    <p class="intro">출근 인원이 다른 날도 견줄 수 있게 '출근 100명당 식수'로 비교했습니다. 행사가 없고 월급날이 아닌 날만 썼습니다(월급날 카드 제외). 100명당 2명 이상 차이 나면 '차이 있음'으로 봅니다.</p>
    <div class="grid">{cards_html}
    </div>
  </section>
</main>
<script type="application/json" id="page-data">{data_json}</script>
<script>
(function () {{
  var data = JSON.parse(document.getElementById('page-data').textContent);
  if (!window.Chart) return;
  Chart.defaults.font.family = "'Noto Sans KR', sans-serif";
  Chart.defaults.font.size = 14;
  data.cards.forEach(function (c, i) {{
    var labels = c.bars.map(function (b) {{ return b.label; }});
    var values = c.bars.map(function (b) {{ return b.value; }});
    var colors = c.bars.map(function (b, j) {{
      if (c.highlight) return b.label === c.highlight ? data.accent : data.gray;
      return j === 0 ? data.accent : data.gray;
    }});
    var min = Math.floor(Math.min.apply(null, values) / 5) * 5 - 5;
    new Chart(document.getElementById('chart' + i), {{
      type: 'bar',
      data: {{ labels: labels, datasets: [{{ data: values, backgroundColor: colors, borderRadius: 4 }}] }},
      options: {{
        indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
        plugins: {{ legend: {{ display: false }},
                   tooltip: {{ callbacks: {{ label: function (ctx) {{ return '100명당 ' + ctx.parsed.x.toFixed(1) + '명'; }} }} }} }},
        scales: {{ x: {{ min: Math.max(0, min), grid: {{ color: '#eef0f2' }} }}, y: {{ grid: {{ display: false }} }} }}
      }}
    }});
  }});
}})();
</script>
</body>
</html>
"""


def main():
    df = load_clean()
    beliefs = load_beliefs()
    if len(beliefs) != 5:
        raise ValueError(f"메모에서 믿음 5개를 찾지 못함: {len(beliefs)}개")
    cards = build_belief_cards(df, beliefs)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(df, cards), encoding="utf-8")

    for c in cards:
        name = "월급날" if c.get("extra") else f"믿음 {c['no']}"
        if c["no"] == 3:
            top = " > ".join(f"{b['label']} {b['value']:.1f}" for b in c["bars"][:3])
            print(f"{name}: {top} … | {c['note']} → {c['verdict']}")
        else:
            a, b = c["bars"]
            print(f"{name}: {a['label']} {a['value']:.1f} ({a['n']}일) vs {b['label']} {b['value']:.1f} ({b['n']}일)"
                  f" | 차이 {c['diff']:+.1f}{' · ' + c['note'] if c['note'] else ''} → {c['verdict']}")
    print(f"페이지: {OUT.as_posix()}")


if __name__ == "__main__":
    main()
