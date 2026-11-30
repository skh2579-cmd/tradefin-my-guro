"""1일차: 바이어 원본(d1_buyers_raw.xlsx) 품질 진단 — 읽기 전용.

원본을 수정하지 않고, 진단 결과(숫자 · 예시)만 화면에 출력한다.
정제(고치는) 로직은 넣지 않는다(2일차 과제).
실행: uv run python scripts/d1_quality_diagnose.py
"""
import re
import sys
from collections import Counter

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = "data/day1/d1_buyers_raw.xlsx"
DICT = "data/data_dictionary.xlsx"

df = pd.read_excel(SRC, sheet_name="buyers", dtype=object)
print(f"# 행 x 열: {df.shape}")


def kind(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "결측"
    return type(v).__name__


# ---------- 1) 열별 유형 · 결측 ----------
print("\n## 열별 유형 · 결측 · 고유값")
for c in df.columns:
    s = df[c]
    types = Counter(kind(v) for v in s)
    blanks = sum(isinstance(v, str) and v.strip() == "" for v in s)
    ws = sum(isinstance(v, str) and v != v.strip() for v in s)
    print(f"{c}: 결측={s.isna().sum()} 빈문자={blanks} 앞뒤공백={ws} "
          f"고유={s.nunique()} 유형={dict(types)}")

# ---------- 2) 중복 ----------
print("\n## 중복")
print("완전 중복 행 수(첫 행 제외):", df.duplicated().sum())
dup_id = df[df["buyer_id"].duplicated(keep=False)].sort_values("buyer_id")
print("buyer_id 중복 행:", len(dup_id))
for bid, g in dup_id.groupby("buyer_id"):
    diff = [c for c in df.columns if g[c].astype(str).nunique() > 1]
    print(f"  {bid}: 엑셀행={list(g.index + 2)} 다른 열={diff}")
    for c in diff:
        print(f"     {c}: {list(g[c])}")
dn = df[df["buyer_name"].duplicated(keep=False)]
print("buyer_name 중복:", dn[["buyer_id", "buyer_name"]].values.tolist())
# 대소문자 · 공백 무시 이름 중복
norm = df["buyer_name"].str.lower().str.replace(r"[\s.,]", "", regex=True)
print("이름 정규화 후 중복:",
      df[norm.duplicated(keep=False)][["buyer_id", "buyer_name"]].values.tolist())

# ---------- 3) 숫자처럼 보이는 글자 ----------
NUM_COLS = ["ar_balance", "max_dpd_days", "overdue_amount", "pay_score", "oecd_crc",
            "revenue_usd_fy2025", "current_ratio_fy2025", "debt_to_equity_fy2025",
            "dso_fy2025", "op_margin_fy2025"]
print("\n## 숫자 열 안의 문자열 값")
for c in NUM_COLS:
    strs = [(df.at[i, "buyer_id"], i + 2, v) for i, v in df[c].items() if isinstance(v, str)]
    print(f"{c}: {len(strs)}건 -> {Counter(v for _, _, v in strs)}")
    for bid, row, v in strs:
        print(f"    {bid} (엑셀 {row}행): {v!r}")

# ---------- 4) 날짜 형식 ----------
PATTERNS = [
    ("YYYY-MM-DD", r"^\d{4}-\d{2}-\d{2}$"),
    ("YYYY.M.D", r"^\d{4}\.\d{1,2}\.\d{1,2}$"),
    ("DD/MM/YYYY(또는 MM/DD)", r"^\d{2}/\d{2}/\d{4}$"),
    ("Mon D YYYY", r"^[A-Z][a-z]{2} \d{1,2} \d{4}$"),
]
print("\n## since_date 형식")
fmt = Counter()
other = []
ambig = []
for i, v in df["since_date"].items():
    s = str(v)
    for name, p in PATTERNS:
        if re.match(p, s):
            fmt[name] += 1
            if name.startswith("DD/MM"):
                a, b = int(s[:2]), int(s[3:5])
                if a <= 12 and b <= 12 and a != b:
                    ambig.append(s)
                if b > 12:
                    print("   MM/DD 로만 읽히는 값:", s)
            break
    else:
        other.append(s)
print(dict(fmt), "기타:", other)
print("슬래시형 중 일·월 모호(둘 다 12 이하):", len(ambig), ambig[:10])
slash = [str(v) for v in df["since_date"] if re.match(PATTERNS[2][1], str(v))]
print("슬래시형 첫 두 자리 >12 (일로 확정):", sum(int(s[:2]) > 12 for s in slash),
      "/ 가운데 두 자리 >12:", sum(int(s[3:5]) > 12 for s in slash))
for name, p in PATTERNS:
    ex = [str(v) for v in df["since_date"] if re.match(p, str(v))][:3]
    print(f"   {name} 예: {ex}")
# 미래 날짜(기준일 2026-09-30 이후)
parsed = []
for v in df["since_date"]:
    s = str(v)
    d = None
    for f in ("%Y-%m-%d", "%Y.%m.%d", "%d/%m/%Y", "%b %d %Y"):
        try:
            d = pd.to_datetime(s, format=f)
            break
        except ValueError:
            pass
    parsed.append(d)
ps = pd.Series(parsed)
print("since_date 범위(가정 DD/MM):", ps.min(), "~", ps.max(),
      "/ 기준일 이후:", (ps > pd.Timestamp("2026-09-30")).sum())

# ---------- 5) 범주 열 표기 ----------
print("\n## 범주 열 값 분포")
for c in ["country", "ar_currency", "region", "industry", "segment", "buyer_type",
          "ksure_insured", "oecd_crc"]:
    print(c, dict(df[c].astype(str).value_counts()))

print("\n## country ↔ country_code 대응")
print(df.groupby("country_code")["country"].unique().to_string())
print("\n## country_code ↔ region 대응")
print(df.groupby("country_code")["region"].unique().to_string())
print("\n## country_code ↔ oecd_crc 대응(국가별 값이 하나여야 함)")
print(df.groupby("country_code")["oecd_crc"].unique().to_string())
print("\n## 통화 ↔ 국가")
print(pd.crosstab(df["country_code"], df["ar_currency"]).to_string())

print("\n## segment · buyer_type · industry 교차")
print(pd.crosstab([df["segment"], df["buyer_type"]], df["industry"].fillna("(결측)")).to_string())
print("industry 결측 행:", df[df["industry"].isna()][["buyer_id", "segment", "buyer_type"]].values.tolist())

# ---------- 6) 결제조건 ----------
print("\n## payment_terms_raw")
vc = df["payment_terms_raw"].value_counts()
print(len(vc), "종")
print(vc.to_string())
ws = [v for v in df["payment_terms_raw"] if v != v.strip()]
print("앞뒤 공백 값:", [repr(v) for v in ws])
# 매핑표: 위 2행은 안내문, 3행째가 헤더(raw_variant · raw_upper · payment_method)
m = pd.read_excel(DICT, sheet_name="payment_terms_map", header=2, dtype=object)
print("매핑표 행:", len(m))
exact = set(m["raw_variant"].astype(str))
upper = set(m["raw_upper"].astype(str))
raw = df["payment_terms_raw"]
print("원문 그대로 매핑표와 일치:", raw.isin(exact).sum(), "/", len(raw))
up = raw.str.strip().str.upper()
print("TRIM·UPPER 후 일치:", up.isin(upper).sum(), "/", len(raw))
print("TRIM·UPPER 후 고유 표기 수:", up.nunique())
miss = df.loc[~up.isin(upper), ["buyer_id", "payment_terms_raw"]]
print("TRIM·UPPER 후에도 매핑표에 없는 표기:", Counter(miss["payment_terms_raw"]))
print("   해당 바이어:", miss.values.tolist())

# ---------- 7) 숫자 범위 · 논리 ----------
print("\n## 숫자 범위(문자열 제외)")
for c in NUM_COLS:
    s = pd.to_numeric(df[c], errors="coerce")
    print(f"{c}: min={s.min()} max={s.max()} 음수={int((s < 0).sum())}")

num = lambda c: pd.to_numeric(df[c], errors="coerce")
ar, od, dpd = num("ar_balance"), num("overdue_amount"), num("max_dpd_days")
print("overdue > ar_balance:", df.loc[od > ar, ["buyer_id", "ar_balance", "overdue_amount"]].values.tolist())
print("dpd>0 인데 overdue=0:", df.loc[(dpd > 0) & (od == 0), ["buyer_id", "max_dpd_days", "overdue_amount"]].values.tolist())
print("dpd=0 인데 overdue>0:", df.loc[(dpd == 0) & (od > 0), ["buyer_id", "max_dpd_days", "overdue_amount"]].values.tolist())
print("ar_balance 상위 5:", df.assign(a=ar).nlargest(5, "a")[["buyer_id", "ar_balance", "ar_currency"]].values.tolist())
print("ar_balance 결측 행:", df.loc[df["ar_balance"].isna(), ["buyer_id", "ar_currency", "overdue_amount"]].values.tolist())
usd = df["ar_currency"].isin(["USD", "usd", "US$"])
print("USD 계열 ar_balance 상위 5:",
      df[usd].assign(a=ar[usd]).nlargest(5, "a")[["buyer_id", "ar_balance", "revenue_usd_fy2025"]].values.tolist())
print("USD 계열 ar_balance 중앙값:", ar[usd].median())
print("pay_score 하위:", df.assign(p=num("pay_score")).nsmallest(5, "p")[["buyer_id", "pay_score"]].values.tolist())

# 재무 결측 패턴
fin = ["revenue_usd_fy2025", "current_ratio_fy2025", "debt_to_equity_fy2025", "dso_fy2025", "op_margin_fy2025"]
nr = df["fin_summary_text"].str.contains("not received")
print("\n재무제표 미수령 문구 행:", nr.sum(), "/ 그중 재무 5열 모두 결측:", df.loc[nr, fin].isna().all(axis=1).sum())
print("미수령 아님 + 일부 결측:", (~nr & df[fin].isna().any(axis=1)).sum(),
      "/ 그중 'not disclosed' 문구:", (~nr & df[fin].isna().any(axis=1) & df["fin_summary_text"].str.contains("not disclosed")).sum())
print("수치 결측인데 문구 없음:",
      df.loc[~nr & df[fin].isna().any(axis=1) & ~df["fin_summary_text"].str.contains("not disclosed"), ["buyer_id", "fin_summary_text"]].values.tolist())

# 요약문 매출 vs 수치 매출
rev_txt = df["fin_summary_text"].str.extract(r"USD ([\d.]+)M")[0].astype(float) * 1e6
rev = num("revenue_usd_fy2025")
gap = (rev_txt - rev).abs() / rev
print("요약문 매출 vs 수치 매출 5% 넘게 차이:",
      df.loc[gap > 0.05, ["buyer_id", "fin_summary_text", "revenue_usd_fy2025"]].values.tolist())
print("요약문엔 매출 있는데 수치 결측:",
      df.loc[rev_txt.notna() & rev.isna(), ["buyer_id"]].values.ravel().tolist())
opm_txt = df["fin_summary_text"].str.extract(r"(-?[\d.]+)% margin")[0]
opm_txt2 = df["fin_summary_text"].str.extract(r"operating margin (-?[\d.]+)%")[0]
opm = opm_txt2.fillna(opm_txt).astype(float) / 100
g2 = (opm - num("op_margin_fy2025")).abs()
print("요약문 영업이익률 vs 수치 0.2%p 넘게 차이:",
      df.loc[g2 > 0.002, ["buyer_id", "fin_summary_text", "op_margin_fy2025"]].values.tolist())
