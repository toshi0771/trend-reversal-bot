"""各条件を満たす銘柄数と、傾きの分布を確認する。通知もDB更新もしない。"""
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from supabase import create_client

from ema_signal import fetch_ohlc

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


def calc(df):
    if len(df) < 250:
        return None
    c = df["Close"]
    e20 = c.ewm(span=20, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean()
    e200 = c.ewm(span=200, adjust=False).mean()
    return dict(
        above50=c.iloc[-1] > e50.iloc[-1],
        above20=c.iloc[-1] >= e20.iloc[-1],
        e50_over_e200=e50.iloc[-1] > e200.iloc[-1],
        slope50=(e50.iloc[-1] / e50.iloc[-21] - 1) * 100,
        slope200=(e200.iloc[-1] / e200.iloc[-21] - 1) * 100,
        prior50=(e50.iloc[-21] / e50.iloc[-41] - 1) * 100,
        now50=(e50.iloc[-1] / e50.iloc[-6] - 1) * 100,
        dev50=(c.iloc[-1] / e50.iloc[-1] - 1) * 100,
    )


def main():
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rows = client.table("trend_watchlist").select("symbol, ticker").eq("is_active", True).execute().data
    recs = []
    for item in rows:
        df = fetch_ohlc(item["ticker"], period="2y")
        r = calc(df) if df is not None else None
        if r:
            recs.append(r)
    d = pd.DataFrame(recs)
    print(f"判定できた銘柄: {len(d)}件\n")

    print("--- 条件ごとの該当数 ---")
    print(f"価格 > 50EMA: {int(d.above50.sum())}")
    print(f"価格 >= 20EMA: {int(d.above20.sum())}")
    print(f"50EMA > 200EMA: {int(d.e50_over_e200.sum())}")
    print(f"50EMA傾き(20日)が +0.5〜+4%: {int(d.slope50.between(0.5, 4).sum())}")
    print(f"200EMA傾き(20日) >= +0.3%: {int((d.slope200 >= 0.3).sum())}")
    print(f"50EMA乖離 0〜8%: {int(d.dev50.between(0, 8).sum())}")
    print(f"[転換上向き] 以前の50EMA傾き <= -1%: {int((d.prior50 <= -1).sum())}")
    print(f"[転換上向き] 直近5日の50EMA傾き > 0: {int((d.now50 > 0).sum())}")
    print(f"[転換上向き] 200EMA傾き >= 0: {int((d.slope200 >= 0).sum())}")
    print(f"[転換下向き] 以前の50EMA傾き >= +1%: {int((d.prior50 >= 1).sum())}")
    print(f"[転換下向き] 直近5日の50EMA傾き < 0: {int((d.now50 < 0).sum())}")
    print(f"[転換下向き] 200EMA傾き <= 0: {int((d.slope200 <= 0).sum())}")

    print("\n--- 傾き(%)の分布 ---")
    cols = ["slope50", "slope200", "prior50", "now50", "dev50"]
    print(d[cols].describe().round(2).to_string())


if __name__ == "__main__":
    main()
    