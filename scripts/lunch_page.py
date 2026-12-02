"""실습 C — 한빛식당 밥 예보 페이지(hanbit_lunch.html)를 계산해서 쓴다.

구역 순서: 머리 → '다음 주 예보'(「8.」) → '이번 주 메뉴판'(「9-⑥」) → '예보 성적표'(「7. 예보관 시험」) → '영양사님 감 검증'(「5. 감 검증」) · 「6. 페이지 규칙」
입력: workbench/day3/outputs/lunch_clean.csv · labs/day3/lab-c/nutritionist_memo.md (읽기만)
출력: workbench/day3/outputs/hanbit_lunch.html (손으로 고치지 않는다 — 같은 입력이면 같은 페이지)
실행: uv run python scripts/lunch_page.py
"""

import html
import json
import re
from pathlib import Path

import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import LinearRegression

CLEAN = Path("workbench/day3/outputs/lunch_clean.csv")
MEMO = Path("labs/day3/lab-c/nutritionist_memo.md")
OUT = Path("workbench/day3/outputs/hanbit_lunch.html")
NEXT = Path("labs/day3/lab-c/next_week_plan.csv")

THRESHOLD = 2.0  # 100명당 2명 이상 차이 = '차이 있음'(사람이 정한 선)
ACCENT = "#0f766e"
WARN = "#c2410c"
GRAY = "#9ca3af"
INK = "#1f2937"

# 「7. 예보관 시험」 설정
SPLIT = "2026-09-14"  # 이 날 전 = 배우는 기간, 이 날부터 = 시험 기간
CAT_COLS = ["요일", "날씨", "메인메뉴", "행사"]
NUM_COLS = ["최고기온", "월급날", "출근예정"]
MENU_MULT = {"돈가스": 1.1, "카레": 1.1, "샐러드": 0.9}  # 나머지 1.0
MARGIN = 10  # AI 준비 = 예보 + 10
COST = 4500  # 1인분 원가(가정)
EVENT_DAYS = {"2026-09-23": "추석 연휴 전날 · 돈가스", "2026-09-30": "비 오는 수요일 · 카레"}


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


# ---------- 예보관 시험 ----------
def make_features(df: pd.DataFrame, temp_median: float, columns=None) -> pd.DataFrame:
    """재료 열을 만든다. 글자 열은 값마다 0/1 열(drop_first 없음), 배울 때와 같은 열로 맞춘다."""
    X = df[CAT_COLS + NUM_COLS].copy()
    X["행사"] = X["행사"].fillna("").replace("", "없음")
    X["최고기온"] = X["최고기온"].fillna(temp_median)
    X = pd.get_dummies(X, columns=CAT_COLS, dtype=int)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0)
    return X.astype(float)


def nutritionist_formula(df_all: pd.DataFrame, day: pd.Series) -> float:
    """그날 전 같은 요일의 실제 식수 4개(가장 가까운 날부터)의 평균 × 메뉴 배수."""
    prev = df_all[(df_all["요일"] == day["요일"]) & (df_all["날짜"] < day["날짜"])].sort_values("날짜").tail(4)
    if len(prev) < 4:
        raise ValueError(f"공식: 앞 기록 4개가 없음 {day['날짜']}")
    return float(prev["식수"].mean() * MENU_MULT.get(day["메인메뉴"], 1.0))


def build_forecast(df: pd.DataFrame) -> dict:
    train = df[df["날짜"] < SPLIT].copy()
    test = df[df["날짜"] >= SPLIT].copy()
    temp_median = float(train["최고기온"].median())
    X_tr = make_features(train, temp_median)
    cols = list(X_tr.columns)
    X_te = make_features(test, temp_median, cols)
    y_tr, y_te = train["식수"].to_numpy(float), test["식수"].to_numpy(float)

    models = {
        "선형 회귀": LinearRegression(),
        "LightGBM": LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15,
                                  min_child_samples=5, random_state=42, verbose=-1),
    }
    preds, scores = {}, {}
    for name, m in models.items():
        m.fit(X_tr.to_numpy(), y_tr)
        p = m.predict(X_te.to_numpy())
        preds[name] = p
        scores[name] = float(abs(p - y_te).mean())
    chosen = min(scores, key=scores.get)

    test["ai"] = preds[chosen]
    test["formula"] = [nutritionist_formula(df, r) for _, r in test.iterrows()]
    test["ai_prep"] = test["ai"] + MARGIN
    test["formula_prep"] = test["formula"]

    def outcome(prep_col, pred_col):
        left = (test[prep_col] - test["식수"]).clip(lower=0)
        short = (test["식수"] - test[prep_col]).clip(lower=0)
        return {
            "mae": r1(abs(test[pred_col] - test["식수"]).mean()),
            "left": int(round(left.sum())), "left_won": int(round(left.sum())) * COST,
            "short": int(round(short.sum())), "short_days": int((short > 0).sum()),
        }

    events = []
    for d, desc in EVENT_DAYS.items():
        row = test[test["날짜"] == d]
        if len(row):
            r = row.iloc[0]
            events.append({"date": d, "label": f"{int(d[5:7])}/{int(d[8:])}", "desc": desc,
                           "actual": int(r["식수"]), "ai": int(round(r["ai"])),
                           "formula": int(round(r["formula"]))})

    return {
        "_model": models[chosen], "_cols": cols, "_temp_median": temp_median,
        "n_train": len(train), "n_test": len(test),
        "test_from": test["날짜"].min(), "test_to": test["날짜"].max(),
        "scores": {k: r1(v) for k, v in scores.items()}, "chosen": chosen,
        "ai": outcome("ai_prep", "ai"), "formula": outcome("formula_prep", "formula"),
        "labels": [f"{int(d[5:7])}/{int(d[8:])}" for d in test["날짜"]],
        "actual": [int(v) for v in test["식수"]],
        "ai_line": [r1(v) for v in test["ai"]],
        "formula_line": [r1(v) for v in test["formula"]],
        "events": events,
    }


def forecast_html(fc: dict) -> str:
    rows = "".join(
        f'<li class="{"win" if k == fc["chosen"] else ""}"><span>{e(k)}</span>'
        f'<b>{v:.1f}인분</b>{"<em>우리 예보관</em>" if k == fc["chosen"] else ""}</li>'
        for k, v in fc["scores"].items())
    ev = "".join(
        f'<li><b>{e(x["label"])}</b> {e(x["desc"])} — 실제 {x["actual"]}명 · AI 예보 {x["ai"]}명 · '
        f'영양사님 공식 {x["formula"]}인분</li>' for x in fc["events"])
    a, f = fc["ai"], fc["formula"]

    def pair(title, av, fv, unit_note=""):
        return (f'<article class="card stat"><p class="tag">{e(title)}</p><div class="duo">'
                f'<div><p class="who">AI 준비</p><p class="big">{av}</p></div>'
                f'<div><p class="who">영양사님 공식</p><p class="big">{fv}</p></div></div>'
                + (f'<p class="muted">{unit_note}</p>' if unit_note else "") + "</article>")

    return f"""
  <section id="scoreboard">
    <h2>예보 성적표</h2>
    <p class="intro">{nw(fc["test_from"])} 전 기록({fc["n_train"]}일)으로 배우고, 그 뒤 {fc["n_test"]}일({nw(fc["test_from"])} – {nw(fc["test_to"])})은 배울 때 보여 주지 않고 시험만 봤습니다.</p>
    <div class="grid">
      <article class="card">
        <p class="tag">예보관 두 명의 시험 성적 — 하루 평균 몇 인분 차이</p>
        <ul class="score">{rows}</ul>
        <p class="nums">복잡한 쪽이 늘 이기지는 않는다 — 시험으로 고른다.</p>
        <p class="muted">설정은 모두 같은 결과를 보려고 고정했습니다.</p>
      </article>
      <article class="card wide">
        <p class="tag">시험 {fc["n_test"]}일 — 실제 · 우리 예보관({e(fc["chosen"])}) · 영양사님 공식</p>
        <div class="chart" style="height:280px"><canvas id="chartForecast" aria-label="시험 기간 식수 선 그래프"></canvas></div>
        <ul class="events">{ev}</ul>
      </article>
    </div>
    <div class="grid three">
      {pair("하루 평균 몇 인분 차이", f'{a["mae"]:.1f}', f'{f["mae"]:.1f}', "AI는 예보, 공식은 준비량 기준")}
      {pair("남은 밥(시험 기간 합계)", f'{a["left"]:,}인분', f'{f["left"]:,}인분',
            f'AI {a["left_won"]:,}원 · 공식 {f["left_won"]:,}원 (1인분 4,500원 가정)')}
      {pair("모자란 밥 = 컵라면을 드신 분", f'{a["short"]:,}인분', f'{f["short"]:,}인분',
            f'모자란 날 AI {a["short_days"]}일 · 공식 {f["short_days"]}일')}
    </div>
    <p class="muted foot">AI 준비 = 우리 예보관의 예보 + 10인분 여유, 영양사님 준비 = 공식 그대로.</p>
  </section>"""


# ---------- 다음 주 예보 ----------
def josa(word: str, with_batchim: str, without: str) -> str:
    """마지막 글자의 받침에 맞춰 조사를 붙인다(예: 카레+인/이 → 카레인, 교육+이/가 → 교육이)."""
    ch = word[-1]
    has = 0xAC00 <= ord(ch) <= 0xD7A3 and (ord(ch) - 0xAC00) % 28 != 0
    return word + (with_batchim if has else without)


def build_next_week(df: pd.DataFrame, fc: dict, cards: list[dict]) -> list[dict]:
    plan = pd.read_csv(NEXT, encoding="utf-8-sig", dtype={"행사": str, "월급날": str})
    plan = plan.rename(columns={"날씨예보": "날씨", "최고기온예보": "최고기온"})
    plan["월급날"] = (plan["월급날"].fillna("").str.strip() == "Y").astype(int)
    plan["행사"] = plan["행사"].fillna("")
    X = make_features(plan, fc["_temp_median"], fc["_cols"])
    pred = fc["_model"].predict(X.to_numpy())
    known_menus = set(df["메인메뉴"])

    # 코멘트 근거 숫자 — 감 검증 카드에서 계산된 값
    by_no = {c["no"]: c for c in cards}
    rain_gap = by_no[1]["diff"]                 # 비 − 맑음 (100명당)
    fri_gap = -by_no[2]["diff"]                 # 월–목 − 금
    pay_gap = -by_no["+"]["diff"]               # 보통 날 − 월급날

    days = []
    for (_, r), p in zip(plan.iterrows(), pred):
        n = int(round(p))
        formula = int(round(nutritionist_formula(df, r)))
        diff = n + MARGIN - formula
        conds = [f"{r['요일']}요일", f"{r['날씨']} 예보", r["메인메뉴"]]
        if r["행사"]:
            conds.append(r["행사"])
        if r["월급날"]:
            conds.append("월급날")
        if r["메인메뉴"] not in known_menus:
            why = f"{josa(r['메인메뉴'], '은', '는')} 지난 기록에 없는 메뉴라 메뉴 영향은 빼고 보았습니다."
        elif r["월급날"]:
            why = f"월급날은 지난 기록에서 출근 100명당 {pay_gap:.1f}명 덜 오셨습니다."
        elif r["날씨"] == "비":
            why = f"비 오는 날은 맑은 날보다 출근 100명당 {rain_gap:.1f}명 더 오셨습니다."
        elif r["요일"] == "금":
            why = f"금요일은 월–목보다 출근 100명당 {fri_gap:.1f}명 덜 오셨습니다."
        elif r["행사"]:
            why = f"{josa(r['행사'], '이', '가')} 있는 날이라 행사 영향을 함께 반영했습니다."
        else:
            why = "특별한 조건이 없는 평범한 날로 보았습니다."
        if diff == 0:
            cmp_ = f"공식({formula}인분)과 같은 양입니다."
        else:
            cmp_ = f"공식({formula}인분)보다 {abs(diff)}인분 {'적게' if diff < 0 else '많이'} 준비하시면 됩니다."
        comment = f"영양사님, {josa(' · '.join(conds), '인', '인')} 날이라 {n}명 오실 것으로 봅니다. {why} {cmp_}"
        days.append({
            "date": r["날짜"], "label": f"{int(r['날짜'][5:7])}/{int(r['날짜'][8:])}", "dow": r["요일"],
            "pred": n, "prep": n + MARGIN, "formula": formula,
            "weather": r["날씨"], "menu": r["메인메뉴"], "event": r["행사"], "payday": int(r["월급날"]),
            "attend": int(r["출근예정"]), "comment": comment, "mark": "",
        })
    hi = max(days, key=lambda d: d["pred"])
    lo = min(days, key=lambda d: d["pred"])
    hi["mark"], lo["mark"] = "이번 주 가장 많은 날", "이번 주 가장 적은 날"
    return days


def next_week_html(days: list[dict], chosen: str) -> str:
    cards = []
    for d in days:
        chips = [d["weather"], d["menu"]] + ([d["event"]] if d["event"] else []) + (["월급날"] if d["payday"] else [])
        chip_html = "".join(f'<span class="chip">{e(c)}</span>' for c in chips)
        mark_cls = " hi" if "많은" in d["mark"] else (" lo" if "적은" in d["mark"] else "")
        mark = f'<p class="mark{mark_cls}">{e(d["mark"])}</p>' if d["mark"] else '<p class="mark empty">&nbsp;</p>'
        cards.append(f"""
      <article class="card day{mark_cls}">
        {mark}
        <p class="date">{e(d["label"])} <span>{e(d["dow"])}요일</span></p>
        <p class="people">{d["pred"]}명</p>
        <p class="prep">준비 {d["prep"]}인분</p>
        <p class="muted">영양사님 공식이면 {d["formula"]}인분</p>
        <div class="chips">{chip_html}</div>
        <p class="comment">{e(d["comment"])}</p>
      </article>""")
    first, last = days[0]["date"], days[-1]["date"]
    return f"""
  <section id="next-week">
    <h2>다음 주 예보</h2>
    <p class="intro">{nw(first)} – {nw(last)} · 우리 예보관({e(chosen)})의 예보이며, 준비는 예보에 10인분을 더한 양입니다. 준비량은 영양사님이 정해 주세요.</p>
    <div class="week">{"".join(cards)}
    </div>
  </section>"""


# ---------- 이번 주 메뉴판(9-⑥ 내 아이디어) ----------
# 그림은 모두 페이지 안 SVG(외부 파일 · 이모지 없음). 색은 글자색 · 강조색 · 회색만 쓴다.
_S = f'stroke="{INK}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"'
_PLATE = f'<ellipse cx="32" cy="44" rx="27" ry="10" fill="#fff" {_S}/>'
MENU_SVG = {
    "돈가스": _PLATE + f'<rect x="14" y="27" width="36" height="17" rx="8" fill="{ACCENT}" fill-opacity=".35" {_S}/>'
              f'<path d="M22 30v11M30 30v11M38 30v11M46 31v9" {_S} fill="none"/>',
    "카레": _PLATE + f'<path d="M10 43a22 10 0 0 1 22-9v10z" fill="#fff" {_S}/>'
            f'<path d="M32 34a22 10 0 0 1 22 9H32z" fill="{ACCENT}" fill-opacity=".45" {_S}/>',
    "샐러드": f'<path d="M8 34h48a24 18 0 0 1-48 0z" fill="#fff" {_S}/>'
              f'<circle cx="22" cy="28" r="7" fill="{ACCENT}" fill-opacity=".45" {_S}/>'
              f'<circle cx="33" cy="25" r="8" fill="{ACCENT}" fill-opacity=".25" {_S}/>'
              f'<circle cx="43" cy="29" r="6" fill="{ACCENT}" fill-opacity=".45" {_S}/>',
    "제육볶음": f'<circle cx="28" cy="36" r="18" fill="#fff" {_S}/><path d="M45 31l15-8" {_S}/>'
                f'<path d="M19 33l6-4M27 40l7-3M30 29l6 2M21 42l5 1" stroke="{ACCENT}" stroke-width="4" stroke-linecap="round"/>',
    "생선구이": _PLATE + f'<path d="M12 36c8-10 26-10 34 0-8 10-26 10-34 0z" fill="{ACCENT}" fill-opacity=".35" {_S}/>'
                f'<path d="M46 36l10-7v14z" fill="{ACCENT}" fill-opacity=".35" {_S}/><circle cx="20" cy="34" r="1.8" fill="{INK}"/>',
}
DEFAULT_MENU_SVG = (f'<path d="M8 32h48a24 18 0 0 1-48 0z" fill="#fff" {_S}/>'
                    f'<path d="M24 24c-3-4 3-6 0-10M34 24c-3-4 3-6 0-10" {_S} fill="none"/>')
EVENT_SVG = {
    "외부 손님 방문": f'<circle cx="11" cy="9" r="4" fill="#fff" {_S}/><circle cx="21" cy="9" r="4" fill="#fff" {_S}/>'
                      f'<path d="M3 26a8 8 0 0 1 16 0M13 26a8 8 0 0 1 16 0" fill="#fff" {_S}/>',
    "전사 교육": f'<rect x="3" y="4" width="26" height="17" rx="2" fill="#fff" {_S}/>'
                 f'<path d="M8 10h16M8 15h10M12 21l-3 7M20 21l3 7" {_S} fill="none"/>',
}
DEFAULT_EVENT_SVG = f'<path d="M7 28V4M7 5h18l-4 6 4 6H7" fill="#fff" {_S}/>'


def weather_svg(w: str) -> str:
    """메뉴 그림 뒤에 까는 날씨 배경(160×110)."""
    if w == "맑음":
        rays = "".join(f'<path d="M128 26 L{128 + 30 * c:.1f} {26 + 30 * s:.1f}" stroke="{ACCENT}" '
                       f'stroke-opacity=".35" stroke-width="3" stroke-linecap="round"/>'
                       for c, s in [(1, 0), (.71, .71), (0, 1), (-.71, .71), (-1, 0), (-.71, -.71), (0, -1), (.71, -.71)])
        return rays + f'<circle cx="128" cy="26" r="16" fill="{ACCENT}" fill-opacity=".22"/>'
    cloud = lambda x, y, o: (f'<g fill="{GRAY}" fill-opacity="{o}"><circle cx="{x}" cy="{y}" r="13"/>'
                             f'<circle cx="{x + 16}" cy="{y - 6}" r="16"/><circle cx="{x + 33}" cy="{y}" r="12"/>'
                             f'<rect x="{x}" y="{y}" width="33" height="12"/></g>')
    if w == "흐림":
        return cloud(14, 26, .35) + cloud(98, 20, .45)
    if w == "비":
        drops = "".join(f'<path d="M{x} {y}l-5 11" stroke="{ACCENT}" stroke-opacity=".45" stroke-width="3" '
                        f'stroke-linecap="round"/>' for x in range(16, 160, 18) for y in (50, 78))
        return cloud(14, 22, .5) + cloud(98, 18, .55) + drops
    if w == "눈":
        flakes = "".join(f'<circle cx="{x}" cy="{y}" r="3" fill="{GRAY}" fill-opacity=".6"/>'
                         for x in range(14, 160, 20) for y in (52, 80))
        return cloud(14, 22, .4) + cloud(98, 18, .45) + flakes
    return ""


def menu_board_html(days: list[dict]) -> str:
    tiles = []
    for d in days:
        menu_svg = MENU_SVG.get(d["menu"], DEFAULT_MENU_SVG)
        ev = ""
        if d["event"]:
            ev = (f'<svg class="ev" viewBox="0 0 32 32" role="img" aria-label="{e(d["event"])}">'
                  f'{EVENT_SVG.get(d["event"], DEFAULT_EVENT_SVG)}</svg>')
        sub = d["weather"] + (f' · {d["event"]}' if d["event"] else "")
        tiles.append(f"""
      <details class="tile">
        <summary>
          <div class="art">
            <svg class="sky" viewBox="0 0 160 110" preserveAspectRatio="xMidYMid slice" aria-hidden="true">{weather_svg(d["weather"])}</svg>
            <div class="dish"><svg viewBox="0 0 64 64" role="img" aria-label="{e(d["menu"])}">{menu_svg}</svg>{ev}</div>
          </div>
          <p class="tname">{e(d["label"])} {e(d["dow"])} · {e(d["menu"])}</p>
          <p class="tsub">{e(sub)}</p>
          <p class="hint">눌러서 준비 인분 보기</p>
        </summary>
        <div class="reveal">
          <p class="portion">{d["prep"]}<span>인분</span></p>
          <p class="muted">예보 {d["pred"]}명 + 여유 {MARGIN}인분</p>
        </div>
      </details>""")
    return f"""
  <section id="menu-board">
    <h2>이번 주 메뉴판</h2>
    <p class="intro">메뉴 그림을 누르면 그날 만들 양이 나옵니다. 그림 뒤 배경은 그날의 날씨 예보이고, 메뉴 옆 작은 그림은 행사입니다.</p>
    <div class="board">{"".join(tiles)}
    </div>
  </section>"""


# ---------- 화면 ----------
BADGE_CLASS = {"맞음": "ok", "반만": "half", "틀림": "bad", "차이 있음": "ok", "차이 작음": "half"}


def e(x) -> str:
    return html.escape(str(x))


def nw(x) -> str:
    """날짜처럼 중간에서 끊기면 안 되는 글을 한 덩어리로 묶는다."""
    return f'<span class="nw">{e(x)}</span>'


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


def method_html(df: pd.DataFrame, fc: dict) -> str:
    names = " · ".join(fc["scores"])
    return f"""
  <section id="method">
    <h2>만든 방법</h2>
    <ul class="method">
      <li>데이터: (가상) 한빛정밀(주) 본사 구내식당의 점심 기록(실습용 가상 자료) · 기록 기간 {nw(df["날짜"].min())} – {nw(df["날짜"].max())} · 정제 뒤 {len(df)}줄</li>
      <li>예보관 두 명: {e(names)} — 최근 {fc["n_test"]}일 시험에서 더 잘 맞힌 {e(fc["chosen"])}을 골랐습니다.</li>
      <li>설정은 모두 같은 결과를 보려고 고정했습니다. 페이지의 숫자는 모두 코드로 계산했습니다.</li>
      <li>예보는 참고 자료이며, 결정은 영양사님이 합니다.</li>
    </ul>
  </section>"""


def render(df: pd.DataFrame, cards: list[dict], fc: dict, week: list[dict]) -> str:
    period = f"{nw(df['날짜'].min())} – {nw(df['날짜'].max())}"
    data = {"accent": ACCENT, "gray": GRAY, "ink": INK, "warn": WARN, "cards": cards,
            "forecast": {k: fc[k] for k in ("labels", "actual", "ai_line", "formula_line", "events", "chosen")},
            "next_week": week}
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
  section + section {{ margin-top: 40px; }}
  .grid + .grid {{ margin-top: 16px; }}
  .card.wide {{ grid-column: span 2; }}
  @media (max-width: 720px) {{ .card.wide {{ grid-column: auto; }} }}
  .grid.three {{ grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); }}
  .score {{ list-style: none; padding: 0; margin: 10px 0 12px; }}
  .score li {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; padding: 8px 0; border-bottom: 1px solid var(--line); }}
  .score li span {{ min-width: 84px; }}
  .score li b {{ font-size: 22px; }}
  .score li.win b {{ color: var(--accent); }}
  .score em {{ font-style: normal; font-size: 14px; color: #fff; background: var(--accent); border-radius: 999px; padding: 0 10px; }}
  .events {{ margin: 12px 0 0; padding-left: 18px; font-size: 15px; }}
  .events li {{ margin-bottom: 4px; }}
  .duo {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 8px 0; }}
  .who {{ margin: 0; font-size: 14px; color: var(--gray); }}
  .big {{ margin: 0; font-size: 26px; font-weight: 700; line-height: 1.3; }}
  .duo div:first-child .big {{ color: var(--accent); }}
  .week {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; }}
  @media (max-width: 900px) {{ .week {{ grid-template-columns: 1fr; }} }}
  .card.day {{ display: flex; flex-direction: column; gap: 4px; }}
  .card.day.hi {{ border: 2px solid var(--accent); }}
  .card.day.lo {{ border: 2px solid #9ca3af; }}
  .mark {{ margin: 0; font-size: 14px; font-weight: 700; color: var(--gray); }}
  .mark.hi {{ color: var(--accent); }}
  .date {{ margin: 0; font-size: 18px; font-weight: 700; }}
  .date span {{ font-weight: 400; color: var(--gray); font-size: 15px; }}
  .people {{ margin: 0; font-size: 40px; font-weight: 700; line-height: 1.2; color: var(--accent); }}
  .prep {{ margin: 0; font-size: 17px; font-weight: 500; }}
  .chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0; }}
  .chip {{ font-size: 14px; border: 1px solid var(--line); background: var(--bg); border-radius: 999px; padding: 1px 10px; }}
  .comment {{ margin: 4px 0 0; font-size: 14px; line-height: 1.6; }}
  .board {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; }}
  @media (max-width: 900px) {{ .board {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
  .tile {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; min-width: 0; }}
  .tile summary {{ list-style: none; cursor: pointer; padding: 0 0 12px; }}
  .tile summary::-webkit-details-marker {{ display: none; }}
  .tile summary:focus-visible {{ outline: 3px solid var(--accent); outline-offset: -3px; }}
  .tile[open] {{ border: 2px solid var(--accent); }}
  .art {{ position: relative; height: 120px; background: var(--bg); }}
  .sky {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
  .dish {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: 2px; }}
  .dish > svg {{ width: 84px; height: 84px; }}
  .dish .ev {{ width: 34px; height: 34px; align-self: flex-start; margin-top: 18px; background: #fff;
               border-radius: 999px; padding: 3px; border: 1px solid var(--line); }}
  .tname {{ margin: 10px 12px 0; font-weight: 700; font-size: 16px; }}
  .tsub {{ margin: 0 12px; color: var(--gray); font-size: 14px; }}
  .hint {{ margin: 6px 12px 0; color: var(--accent); font-size: 14px; font-weight: 500; }}
  .tile[open] .hint {{ display: none; }}
  .reveal {{ padding: 0 12px 14px; }}
  .portion {{ margin: 0; font-size: 36px; font-weight: 700; color: var(--accent); line-height: 1.2; }}
  .portion span {{ font-size: 16px; margin-left: 2px; }}
  .nw {{ white-space: nowrap; }}
  .foot {{ margin-top: 12px; }}
  @media (max-width: 900px) {{ .mark.empty {{ display: none; }} }}
  .method {{ background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 16px 16px 16px 34px;
             margin: 8px 0 0; font-size: 15px; }}
  .method li {{ margin-bottom: 6px; }}
</style>
</head>
<body>
<header>
  <div class="wrap">
    <h1>한빛식당 밥 예보</h1>
    <p class="lead">(가상) 한빛정밀(주) 본사 구내식당 · 기록 기간 {period} · 만든 사람 총무팀 최 대리(가상)</p>
  </div>
</header>
<main class="wrap">{next_week_html(week, fc["chosen"])}{menu_board_html(week)}{forecast_html(fc)}
  <section id="belief">
    <h2>영양사님 감 검증</h2>
    <p class="intro">출근 인원이 다른 날도 견줄 수 있게 '출근 100명당 식수'로 비교했습니다. 행사가 없고 월급날이 아닌 날만 썼습니다(월급날 카드 제외). 100명당 2명 이상 차이 나면 '차이 있음'으로 봅니다.</p>
    <div class="grid">{cards_html}
    </div>
  </section>{method_html(df, fc)}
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
    var max = Math.ceil(Math.max.apply(null, values) / 5) * 5;
    new Chart(document.getElementById('chart' + i), {{
      type: 'bar',
      data: {{ labels: labels, datasets: [{{ data: values, backgroundColor: colors, borderRadius: 4 }}] }},
      options: {{
        indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
        plugins: {{ legend: {{ display: false }},
                   tooltip: {{ callbacks: {{ label: function (ctx) {{ return '100명당 ' + ctx.parsed.x.toFixed(1) + '명'; }} }} }} }},
        scales: {{ x: {{ min: Math.max(0, min), max: max, ticks: {{ stepSize: 5 }}, grid: {{ color: '#eef0f2' }} }},
                  y: {{ grid: {{ display: false }} }} }}
      }}
    }});
  }});

  var f = data.forecast;
  var marks = f.events.map(function (x) {{ return x.label; }});
  function radius(base, big) {{
    return f.labels.map(function (l) {{ return marks.indexOf(l) >= 0 ? big : base; }});
  }}
  new Chart(document.getElementById('chartForecast'), {{
    type: 'line',
    data: {{
      labels: f.labels,
      datasets: [
        {{ label: '실제', data: f.actual, borderColor: data.ink, backgroundColor: data.ink,
           pointRadius: radius(2, 7), pointBackgroundColor: f.labels.map(function (l) {{
             return marks.indexOf(l) >= 0 ? data.warn : data.ink; }}), borderWidth: 2 }},
        {{ label: '우리 예보관(' + f.chosen + ')', data: f.ai_line, borderColor: data.accent,
           backgroundColor: data.accent, pointRadius: 2, borderWidth: 2 }},
        {{ label: '영양사님 공식', data: f.formula_line, borderColor: data.gray, backgroundColor: data.gray,
           borderDash: [6, 4], pointRadius: 2, borderWidth: 2 }}
      ]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: {{ mode: 'index', intersect: false }},
      plugins: {{ legend: {{ position: 'bottom', labels: {{ boxWidth: 14 }} }} }},
      scales: {{ y: {{ grid: {{ color: '#eef0f2' }} }}, x: {{ grid: {{ display: false }},
                 ticks: {{ maxRotation: 0, autoSkip: true }} }} }}
    }}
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
    fc = build_forecast(df)
    week = build_next_week(df, fc, cards)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    page = render(df, cards, fc, week)
    OUT.write_text(page, encoding="utf-8")

    print("다음 주 예보:")
    for d in week:
        print(f"  {d['date']}({d['dow']}) {d['menu']} · {d['weather']}: 예보 {d['pred']}명 · 준비 {d['prep']}인분"
              f" · 공식 {d['formula']}인분{' ← ' + d['mark'] if d['mark'] else ''}")
        print(f"    {d['comment']}")
    order = re.findall(r'<section id="([^"]+)"', page)
    print("구역 순서: 머리 → " + " → ".join(order))

    print(f"배우는 기간 {fc['n_train']}일 · 시험 기간 {fc['n_test']}일 ({fc['test_from']} – {fc['test_to']})")
    print("시험 성적(하루 평균 몇 인분 차이): "
          + " · ".join(f"{k} {v:.1f}" for k, v in fc["scores"].items()) + f" → 고른 쪽: {fc['chosen']}")
    for x in fc["events"]:
        print(f"{x['date']} {x['desc']}: 실제 {x['actual']} · AI 예보 {x['ai']} · 공식 {x['formula']}")
    for who in ("ai", "formula"):
        o = fc[who]
        print(f"{'AI' if who == 'ai' else '공식'}: 평균 차이 {o['mae']:.1f} · 남은 밥 {o['left']}인분 "
              f"({o['left_won']:,}원) · 모자란 밥 {o['short']}인분 · 모자란 날 {o['short_days']}일")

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
