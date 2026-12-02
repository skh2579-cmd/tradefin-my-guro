"""바이어 리스크 보드 첫 화면(v1)을 만든다.

입력: labs/day3/lab-d/buyer_board.csv (읽기만)
출력: workbench/day3/outputs/buyer_board.html (데이터 · 모양 · 스크립트를 한 파일에)
실행: uv run python scripts/board_page.py
같은 입력이면 같은 결과(시각 · 난수를 쓰지 않는다).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# TOKENS — workbench/day3/outputs/design.md의 토큰 표를 그대로 옮긴 것.
# CSS는 이 값으로 만든 :root 변수(var(--…))만 쓴다.
# ---------------------------------------------------------------------------
TOKENS = {
    # 색 6개
    "bg": "#F6F5F2",
    "surface": "#FFFFFF",
    "border": "#E2E0DA",
    "text": "#1C1B19",
    "text-muted": "#5C5A55",
    "accent": "#1F4E79",
    # 등급 색 4개 + 라벨 글자색
    "grade-s": "#2E7D32",
    "grade-s-ink": "#FFFFFF",
    "grade-a": "#A5BD3A",
    "grade-a-ink": "#1C1B19",
    "grade-b": "#E9A23B",
    "grade-b-ink": "#1C1B19",
    "grade-c": "#C62828",
    "grade-c-ink": "#FFFFFF",
    # 글꼴
    "font": "'Noto Sans KR', sans-serif",
    # 글자 크기 6단계
    "fs-xs": "12px",
    "fs-sm": "14px",
    "fs-md": "16px",
    "fs-lg": "20px",
    "fs-xl": "28px",
    "fs-2xl": "40px",
    # 간격(4의 배수)
    "sp-1": "4px",
    "sp-2": "8px",
    "sp-3": "12px",
    "sp-4": "16px",
    "sp-6": "24px",
    "sp-8": "32px",
    "sp-12": "48px",
    # 모서리 · 그림자 · 폭
    "radius": "6px",
    "radius-sm": "4px",
    "shadow": "none",
    "maxw": "1120px",
}

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "labs" / "day3" / "lab-d" / "buyer_board.csv"
OUT = ROOT / "workbench" / "day3" / "outputs" / "buyer_board.html"

BASE_DATE = "2026-09-30"
DEFAULT_LINE_PCT = 17

COUNTRY_KO = {
    "ARE": "아랍에미리트", "BRA": "브라질", "CHN": "중국", "DEU": "독일",
    "EGY": "이집트", "GBR": "영국", "IDN": "인도네시아", "IND": "인도",
    "JPN": "일본", "MEX": "멕시코", "MYS": "말레이시아", "NGA": "나이지리아",
    "NLD": "네덜란드", "POL": "폴란드", "SAU": "사우디아라비아", "THA": "태국",
    "TUR": "튀르키예", "TWN": "대만", "USA": "미국", "VNM": "베트남",
}


def grade_for(pd30: float, line: float) -> str:
    """등급 규칙 — C부터 검사한다."""
    if pd30 >= line:
        return "C"
    if pd30 >= line / 2:
        return "B"
    if pd30 >= line / 4:
        return "A"
    return "S"


def money(v: float) -> str:
    return f"${round(v):,}"


def load() -> pd.DataFrame:
    return pd.read_csv(SRC, encoding="utf-8-sig")


def to_records(df: pd.DataFrame) -> list[dict]:
    unknown = sorted(set(df["country_code"]) - set(COUNTRY_KO))
    if unknown:
        print(f"[경고] 한글 이름이 없는 나라 코드: {', '.join(unknown)} — 코드 그대로 표시")

    def clean(v):
        return None if pd.isna(v) else v

    rows = []
    for r in df.sort_values("buyer_id").itertuples(index=False):
        rows.append({
            "id": r.buyer_id,
            "name": r.buyer_name,
            "country": COUNTRY_KO.get(r.country_code, r.country_code),
            "region": r.region,
            "ar": int(r.open_ar_usd),
            "od": int(r.overdue_usd),
            "pd": float(r.pd_30d),
            "sig": clean(r.signal_1),
        })
    return rows


def report(df: pd.DataFrame) -> None:
    line = DEFAULT_LINE_PCT / 100
    regraded = df["pd_30d"].map(lambda p: grade_for(p, line))
    match = int((regraded == df["grade"]).sum())
    counts = df["grade"].value_counts().reindex(list("SABC"), fill_value=0)
    c_ar = df.loc[df["grade"] == "C", "open_ar_usd"].sum()
    total = df["open_ar_usd"].sum()

    print(f"행 수: {len(df)}")
    print("등급별 곳 수(grade 열): " + " · ".join(f"{g} {n}" for g, n in counts.items()))
    print(f"C등급 채권: {money(c_ar)} / 전체 채권: {money(total)} ({c_ar / total * 100:.2f}%)")
    print(f"grade 열 vs 17% 규칙 재등급 일치: {match}/{len(df)}"
          + (" — 모두 같음" if match == len(df) else " — 다른 줄 있음, 확인 필요"))


def css_vars() -> str:
    return "\n".join(f"  --{k}: {v};" for k, v in TOKENS.items())


CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--text);
  font-family: var(--font);
  font-size: var(--fs-md);
  line-height: 1.5;
  word-break: keep-all;
  overflow-wrap: break-word;
}
.wrap { max-width: var(--maxw); margin: 0 auto; padding: var(--sp-12) var(--sp-6); }
.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
h1, h2, p { margin: 0; }

/* 머리 */
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: var(--sp-4); flex-wrap: wrap; }
.head h1 { font-size: var(--fs-2xl); font-weight: 700; line-height: 1.2; color: var(--text); }
.head .sub { margin-top: var(--sp-2); color: var(--text-muted); font-size: var(--fs-md); }
.head .date { color: var(--text-muted); font-size: var(--fs-sm); }

section { margin-top: var(--sp-12); }
h2 { font-size: var(--fs-lg); font-weight: 700; color: var(--text); margin-bottom: var(--sp-4); }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); box-shadow: var(--shadow); padding: var(--sp-6); }
.muted { color: var(--text-muted); }
.small { font-size: var(--fs-sm); }

/* KPI */
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--sp-4); }
.kpi .label { font-size: var(--fs-sm); color: var(--text-muted); font-weight: 500; }
.kpi .value { margin-top: var(--sp-2); font-weight: 700; color: var(--text); line-height: 1.2; overflow: hidden; }
.kpi .note { margin-top: var(--sp-1); font-size: var(--fs-sm); color: var(--text-muted); }
.fs-2xl { font-size: var(--fs-2xl); }
.fs-xl { font-size: var(--fs-xl); }
.fs-lg { font-size: var(--fs-lg); }
.fs-md { font-size: var(--fs-md); }

/* 등급 분포 + 슬라이더 */
.split { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: var(--sp-4); }
.gbar { display: flex; height: var(--sp-12); border-radius: var(--radius-sm); overflow: hidden; gap: var(--sp-1); background: var(--surface); }
.gseg { display: flex; align-items: center; justify-content: center; font-size: var(--fs-sm); font-weight: 700; min-width: var(--sp-6); }
.g-S { background: var(--grade-s); color: var(--grade-s-ink); }
.g-A { background: var(--grade-a); color: var(--grade-a-ink); }
.g-B { background: var(--grade-b); color: var(--grade-b-ink); }
.g-C { background: var(--grade-c); color: var(--grade-c-ink); }
.glist { list-style: none; margin: var(--sp-4) 0 0; padding: 0; }
.glist li { display: flex; align-items: center; gap: var(--sp-3); padding: var(--sp-2) 0; border-top: 1px solid var(--border); }
.glist li:first-child { border-top: none; }
.glist .gname { flex: 1; color: var(--text); font-size: var(--fs-sm); }
.glist .cnt { min-width: var(--sp-12); text-align: right; }
.glist .amt { min-width: calc(var(--sp-12) * 2); text-align: right; }
.badge { display: inline-block; min-width: var(--sp-6); text-align: center; padding: var(--sp-1) var(--sp-2); border-radius: var(--radius-sm); font-size: var(--fs-sm); font-weight: 700; line-height: 1; }

.slider-head { display: flex; justify-content: space-between; align-items: baseline; }
.slider-head .label { font-size: var(--fs-sm); color: var(--text-muted); font-weight: 500; }
.slider-head .val { font-size: var(--fs-xl); font-weight: 700; color: var(--accent); }
input[type=range] { width: 100%; margin: var(--sp-4) 0 var(--sp-1); accent-color: var(--accent); }
.range-ends { display: flex; justify-content: space-between; font-size: var(--fs-xs); color: var(--text-muted); }
.rule { margin-top: var(--sp-4); font-size: var(--fs-sm); color: var(--text-muted); }
.delta { margin-top: var(--sp-4); padding-top: var(--sp-4); border-top: 1px solid var(--border); font-size: var(--fs-md); color: var(--text); font-weight: 500; }

/* 위험 상위 10 — 표 */
table { width: 100%; border-collapse: collapse; font-size: var(--fs-sm); }
th { text-align: left; color: var(--text-muted); font-weight: 500; padding: var(--sp-2) var(--sp-3); border-bottom: 1px solid var(--border); white-space: nowrap; }
td { padding: var(--sp-3); border-bottom: 1px solid var(--border); vertical-align: top; color: var(--text); }
tr:last-child td { border-bottom: none; }
th.r, td.r { text-align: right; }
td.rank { color: var(--text-muted); width: var(--sp-8); }
.cards { display: none; }

/* 위험 상위 10 — 카드(휴대폰) */
.bcard { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: var(--sp-4); margin-top: var(--sp-3); }
.bcard:first-child { margin-top: 0; }
.bcard .top { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--sp-3); }
.bcard .name { font-weight: 700; font-size: var(--fs-md); color: var(--text); }
.bcard .meta { margin-top: var(--sp-1); font-size: var(--fs-sm); color: var(--text-muted); }
.bcard dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--sp-2); margin: var(--sp-3) 0 0; }
.bcard dt { font-size: var(--fs-xs); color: var(--text-muted); }
.bcard dd { margin: 0; font-size: var(--fs-sm); font-weight: 500; color: var(--text); }
.bcard .sig { margin-top: var(--sp-3); font-size: var(--fs-sm); color: var(--text); }

/* 지역별 채권 */
.region { padding: var(--sp-3) 0; border-top: 1px solid var(--border); }
.region:first-child { border-top: none; padding-top: 0; }
.region .row { display: flex; justify-content: space-between; align-items: baseline; gap: var(--sp-3); flex-wrap: wrap; }
.region .rname { font-size: var(--fs-sm); font-weight: 500; color: var(--text); }
.region .ramt { font-size: var(--fs-sm); color: var(--text); }
.region .rc { color: var(--text-muted); margin-left: var(--sp-2); }
.rtrack { margin-top: var(--sp-2); height: var(--sp-3); }
.rbar { display: flex; height: 100%; border-radius: var(--radius-sm); overflow: hidden; background: var(--border); }
.rbar .c { background: var(--grade-c); height: 100%; }
.legend { display: flex; gap: var(--sp-4); margin-bottom: var(--sp-4); font-size: var(--fs-sm); color: var(--text-muted); flex-wrap: wrap; }
.legend span::before { content: ""; display: inline-block; width: var(--sp-3); height: var(--sp-3); border-radius: var(--radius-sm); margin-right: var(--sp-1); vertical-align: middle; }
.legend .lc::before { background: var(--grade-c); }
.legend .lo::before { background: var(--border); }

footer { margin-top: var(--sp-12); padding-top: var(--sp-4); border-top: 1px solid var(--border); font-size: var(--fs-xs); color: var(--text-muted); }

@media (max-width: 900px) {
  .split { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 639px) {
  .wrap { padding: var(--sp-8) var(--sp-6); }
  .head h1 { font-size: var(--fs-xl); }
  section { margin-top: var(--sp-8); }
  .card { padding: var(--sp-4); }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--sp-3); }
  .table-wrap { display: none; }
  .cards { display: block; }
  .glist .amt { min-width: 0; }
  footer { margin-top: var(--sp-8); }
}
"""

JS = r"""
(function () {
  var D = window.BOARD;
  var rows = D.rows;
  var DEFAULT = D.defaultLine;
  var GRADES = ["S", "A", "B", "C"];

  function grade(p, line) {
    if (p >= line) return "C";
    if (p >= line / 2) return "B";
    if (p >= line / 4) return "A";
    return "S";
  }
  function money(v) { return "$" + Math.round(v).toLocaleString("en-US"); }
  function signedMoney(v) { return (v < 0 ? "−" : "+") + money(Math.abs(v)); }
  function signedInt(v) { return (v < 0 ? "−" : "+") + Math.abs(v); }
  function pct1(p) { return (p * 100).toFixed(1) + "%"; }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function $(id) { return document.getElementById(id); }
  function badge(g) { return '<span class="badge g-' + g + '">' + g + "</span>"; }

  var totalAr = rows.reduce(function (s, r) { return s + r.ar; }, 0);
  var odRows = rows.filter(function (r) { return r.od > 0; });
  var totalOd = odRows.reduce(function (s, r) { return s + r.od; }, 0);
  var top10 = rows.slice().sort(function (a, b) {
    return b.pd - a.pd || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }).slice(0, 10);

  function summarize(pctLine) {
    var line = pctLine / 100;
    var s = { cnt: { S: 0, A: 0, B: 0, C: 0 }, ar: { S: 0, A: 0, B: 0, C: 0 }, region: {} };
    rows.forEach(function (r) {
      var g = grade(r.pd, line);
      s.cnt[g] += 1;
      s.ar[g] += r.ar;
      if (!s.region[r.region]) s.region[r.region] = { total: 0, c: 0 };
      s.region[r.region].total += r.ar;
      if (g === "C") s.region[r.region].c += r.ar;
    });
    return s;
  }
  var base = summarize(DEFAULT);

  function fitNumbers() {
    var steps = ["fs-2xl", "fs-xl", "fs-lg", "fs-md"];
    document.querySelectorAll(".fit").forEach(function (el) {
      for (var i = 0; i < steps.length; i++) {
        steps.forEach(function (c) { el.classList.remove(c); });
        el.classList.add(steps[i]);
        if (el.scrollWidth <= el.clientWidth) break;
      }
    });
  }

  function render(pctLine) {
    var line = pctLine / 100;
    var s = summarize(pctLine);

    // 2. KPI
    $("k-c-cnt").textContent = s.cnt.C + "곳";
    $("k-c-cnt-note").textContent = "위험 선 " + pctLine + "% 이상 · 전체 " + rows.length + "곳 중";
    $("k-c-ar").textContent = money(s.ar.C);
    $("k-c-ar-note").textContent = "전체 채권의 " + (totalAr ? (s.ar.C / totalAr * 100).toFixed(1) : "0.0") + "%";
    $("k-total").textContent = money(totalAr);
    $("k-total-note").textContent = rows.length + "곳";
    $("k-od").textContent = money(totalOd);
    $("k-od-note").textContent = "연체 있는 곳 " + odRows.length + "곳";

    // 3. 등급 분포
    $("gbar").innerHTML = GRADES.filter(function (g) { return s.cnt[g] > 0; }).map(function (g) {
      return '<div class="gseg g-' + g + '" style="flex:' + s.cnt[g] + ' 0 0" title="' + g + "등급 " + s.cnt[g] + '곳">' + g + "</div>";
    }).join("");
    $("glist").innerHTML = GRADES.map(function (g) {
      return "<li>" + badge(g) + '<span class="gname">' + g + '등급</span><span class="num cnt">' + s.cnt[g] + '곳</span><span class="num amt">' + money(s.ar[g]) + "</span></li>";
    }).join("");

    // 4. 슬라이더 변화 한 줄
    $("line-val").textContent = pctLine + "%";
    var dc = s.cnt.C - base.cnt.C, da = s.ar.C - base.ar.C;
    $("delta").innerHTML = "처음 " + DEFAULT + "%보다 C등급 " + '<span class="num">' + signedInt(dc) + "곳</span> · " + '<span class="num">' + signedMoney(da) + "</span>";

    // 5. 위험 상위 10
    $("top-body").innerHTML = top10.map(function (r, i) {
      var g = grade(r.pd, line);
      return "<tr>" +
        '<td class="rank num">' + (i + 1) + "</td>" +
        "<td>" + esc(r.name) + "</td>" +
        "<td>" + esc(r.country) + "</td>" +
        "<td>" + badge(g) + "</td>" +
        '<td class="r num">' + pct1(r.pd) + "</td>" +
        '<td class="r num">' + money(r.ar) + "</td>" +
        '<td class="r num">' + money(r.od) + "</td>" +
        "<td>" + (r.sig == null ? "–" : esc(r.sig)) + "</td>" +
        "</tr>";
    }).join("");
    $("top-cards").innerHTML = top10.map(function (r, i) {
      var g = grade(r.pd, line);
      return '<div class="bcard"><div class="top"><div><div class="name">' + (i + 1) + ". " + esc(r.name) + '</div><div class="meta">' + esc(r.country) + "</div></div>" + badge(g) + "</div>" +
        "<dl><div><dt>위험 점수</dt><dd class=\"num\">" + pct1(r.pd) + "</dd></div>" +
        "<div><dt>채권</dt><dd class=\"num\">" + money(r.ar) + "</dd></div>" +
        "<div><dt>연체</dt><dd class=\"num\">" + money(r.od) + "</dd></div></dl>" +
        '<div class="sig">' + (r.sig == null ? "–" : esc(r.sig)) + "</div></div>";
    }).join("");

    // 6. 지역별 채권
    var regions = Object.keys(s.region).map(function (k) { return { name: k, total: s.region[k].total, c: s.region[k].c }; })
      .sort(function (a, b) { return b.total - a.total || (a.name < b.name ? -1 : 1); });
    var max = regions.length ? regions[0].total : 0;
    $("regions").innerHTML = regions.map(function (r) {
      var w = max ? r.total / max * 100 : 0;
      var cw = r.total ? r.c / r.total * 100 : 0;
      return '<div class="region"><div class="row"><span class="rname">' + esc(r.name) + '</span><span class="ramt"><span class="num">' + money(r.total) + '</span><span class="rc num">C ' + money(r.c) + "</span></span></div>" +
        '<div class="rtrack"><div class="rbar" style="width:' + w.toFixed(2) + '%"><div class="c" style="width:' + cw.toFixed(2) + '%"></div></div></div></div>';
    }).join("");

    fitNumbers();
  }

  var slider = $("line");
  slider.addEventListener("input", function () { render(parseInt(slider.value, 10)); });
  window.addEventListener("resize", fitNumbers);
  render(DEFAULT);
})();
"""

HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>바이어 리스크 한눈에</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root {
__VARS__
}
__CSS__
</style>
</head>
<body>
<div class="wrap">
  <header class="head">
    <div>
      <h1>바이어 리스크 한눈에</h1>
      <p class="sub">(가상) 한빛정밀(주) 바이어 150곳 · 합성 데이터</p>
    </div>
    <p class="date num">기준일 __DATE__</p>
  </header>

  <section aria-label="핵심 숫자">
    <div class="kpis">
      <div class="card kpi"><div class="label">위험 바이어(C등급)</div><div class="value num fit" id="k-c-cnt"></div><div class="note" id="k-c-cnt-note"></div></div>
      <div class="card kpi"><div class="label">C등급 채권</div><div class="value num fit" id="k-c-ar"></div><div class="note" id="k-c-ar-note"></div></div>
      <div class="card kpi"><div class="label">전체 채권</div><div class="value num fit" id="k-total"></div><div class="note" id="k-total-note"></div></div>
      <div class="card kpi"><div class="label">연체 금액</div><div class="value num fit" id="k-od"></div><div class="note" id="k-od-note"></div></div>
    </div>
  </section>

  <section class="split">
    <div class="card">
      <h2>신호등 등급 분포</h2>
      <div class="gbar" id="gbar" role="img" aria-label="등급별 곳 수 막대"></div>
      <ul class="glist" id="glist"></ul>
    </div>
    <div class="card">
      <h2>위험 선</h2>
      <div class="slider-head"><label class="label" for="line">위험 점수가 이 선 이상이면 C등급</label><span class="val num" id="line-val"></span></div>
      <input type="range" id="line" min="5" max="30" step="1" value="__LINE__">
      <div class="range-ends num"><span>5%</span><span>30%</span></div>
      <p class="rule">선의 절반 이상은 B, 4분의 1 이상은 A, 나머지는 S입니다.</p>
      <p class="delta" id="delta"></p>
    </div>
  </section>

  <section>
    <h2>위험 상위 10 — 이번 주 전화할 곳</h2>
    <div class="card table-wrap">
      <table>
        <thead><tr><th>순위</th><th>바이어</th><th>나라</th><th>등급</th><th class="r">위험 점수</th><th class="r">채권</th><th class="r">연체</th><th>위험 신호</th></tr></thead>
        <tbody id="top-body"></tbody>
      </table>
    </div>
    <div class="cards" id="top-cards"></div>
  </section>

  <section>
    <h2>지역별 채권</h2>
    <div class="card">
      <div class="legend"><span class="lc">지금 C등급인 채권</span><span class="lo">나머지 채권</span></div>
      <div id="regions"></div>
    </div>
  </section>

  <footer>(가상) 합성 데이터 · 기준일 __DATE__ · 위험 점수는 판단을 돕는 값이고 결정은 사람이 합니다</footer>
</div>
<script>
window.BOARD = __DATA__;
</script>
<script>
__JS__
</script>
</body>
</html>
"""


def build_html(records: list[dict]) -> str:
    data = {"defaultLine": DEFAULT_LINE_PCT, "rows": records}
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    data_json = data_json.replace("</", "<\\/")
    return (HTML
            .replace("__VARS__", css_vars())
            .replace("__CSS__", CSS.strip())
            .replace("__JS__", JS.strip())
            .replace("__DATE__", BASE_DATE)
            .replace("__LINE__", str(DEFAULT_LINE_PCT))
            .replace("__DATA__", data_json))


def main() -> None:
    df = load()
    report(df)
    html = build_html(to_records(df))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8", newline="\n")
    print(f"저장: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
