"""判定基準を変えたときの件数を比べる(表示のみ。DBには書き込みません)"""
import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client
from ema_signal import fetch_ohlc
import dashboard_rules as R

UP = {
    "A 今の基準": {},
    "B 毎月の上昇率の下限を 0% に": dict(UP_MONTH_SLOPE_MIN=0.0),
    "C 毎月の上昇率の上限を 8% に": dict(UP_MONTH_SLOPE_MAX=8.0),
    "D 50EMAとの乖離の上限を 12% に": dict(UP_MAX_DEV50=12.0),
    "E B+C+D": dict(UP_MONTH_SLOPE_MIN=0.0, UP_MONTH_SLOPE_MAX=8.0, UP_MAX_DEV50=12.0),
}
WICK = {
    "A 今の基準(3日以内・10%以内・ひげ5割)": {},
    "B 5日以内・15%以内・ひげ5割": dict(WICK_DAYS=5, ZONE_PCT=15.0),
    "C 5日以内・15%以内・ひげ4割": dict(WICK_DAYS=5, ZONE_PCT=15.0, WICK_RATIO_MIN=0.4, WICK_BODY_MIN=1.0),
    "D 10日以内・15%以内・ひげ4割": dict(WICK_DAYS=10, ZONE_PCT=15.0, WICK_RATIO_MIN=0.4, WICK_BODY_MIN=1.0),
}
KEYS = {k for v in (*UP.values(), *WICK.values()) for k in v}
BASE = {k: getattr(R, k) for k in KEYS}


def run(data, changes):
    for k, v in {**BASE, **changes}.items():
        setattr(R, k, v)
    out = {"up": [], "rev_up": [], "rev_down": []}
    for sym, df in data:
        r = R.judge(df)
        if r and r["kind"]:
            out[r["kind"]].append(sym)
    return out


def show(names):
    return f"{len(names)}件  {' '.join(names)}"


load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
watch = (client.table("trend_watchlist").select("symbol, ticker, asset_class")
         .eq("is_active", True).execute().data)
data = [(w["symbol"], fetch_ohlc(w["ticker"], period="2y")) for w in watch]

print("\n=== 比較結果 ===")
print("■ 上昇中")
for label, ch in UP.items():
    print(f"  {label}: {show(run(data, ch)['up'])}")
print("■ 転換(ひげ)")
for label, ch in WICK.items():
    res = run(data, ch)
    print(f"  {label}")
    print(f"    下ひげ {show(res['rev_up'])}")
    print(f"    上ひげ {show(res['rev_down'])}")