"""ダッシュボード用の判定(上昇中・転換2種)の件数確認。通知もDB更新もしない。"""
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from ema_signal import fetch_ohlc

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

# --- しきい値(件数を見て調整する) ---
UP_EMA50_SLOPE_MIN = 0.5     # 上昇中: 50EMAの20日傾き(%)の下限
UP_EMA50_SLOPE_MAX = 4.0     # 上昇中: 同上限(これを超える急騰は除く)
UP_EMA200_SLOPE_MIN = 0.3    # 上昇中: 200EMAの20日傾き(%)以上
UP_MAX_DEV50 = 8.0           # 上昇中: 価格の50EMA乖離(%)の上限
REV_EMA50_PRIOR = 1.0        # 転換: 20〜40日前の50EMAの傾き(%)の大きさ
REV_EMA50_NOW = 0.0          # 転換: 直近5日の50EMAの傾き(%)の向き判定
REV_EMA200_SLOPE = 0.0       # 転換: 200EMAの20日傾き(%)の向き判定


def judge(df):
    if len(df) < 250:
        return None
    c = df["Close"]
    e20 = c.ewm(span=20, adjust=False).mean()
    e50 = c.ewm(span=50, adjust=False).mean()
    e200 = c.ewm(span=200, adjust=False).mean()

    close, v20, v50, v200 = c.iloc[-1], e20.iloc[-1], e50.iloc[-1], e200.iloc[-1]
    slope50 = (e50.iloc[-1] / e50.iloc[-21] - 1) * 100
    slope200 = (e200.iloc[-1] / e200.iloc[-21] - 1) * 100
    prior50 = (e50.iloc[-21] / e50.iloc[-41] - 1) * 100
    now50 = (e50.iloc[-1] / e50.iloc[-6] - 1) * 100
    dev50 = (close / v50 - 1) * 100

    up = (close > v50 and v50 > v200
          and UP_EMA50_SLOPE_MIN <= slope50 <= UP_EMA50_SLOPE_MAX
          and slope200 >= UP_EMA200_SLOPE_MIN and dev50 <= UP_MAX_DEV50)
    rev_up = (not up and prior50 <= -REV_EMA50_PRIOR and now50 > REV_EMA50_NOW
              and slope200 >= REV_EMA200_SLOPE and close >= v20)
    rev_down = (prior50 >= REV_EMA50_PRIOR and now50 < -REV_EMA50_NOW
                and slope200 <= REV_EMA200_SLOPE and close <= v20)
    kind = "up" if up else ("rev_up" if rev_up else ("rev_down" if rev_down else None))
    return dict(close=close, slope50=slope50, slope200=slope200,
                prior50=prior50, now50=now50, dev50=dev50, kind=kind)


def main():
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rows = (client.table("trend_watchlist").select("symbol, ticker, asset_class")
            .eq("is_active", True).execute().data)
    print(f"対象(全監視銘柄): {len(rows)}件")

    groups = {"up": [], "rev_up": [], "rev_down": []}
    n = 0
    for item in rows:
        df = fetch_ohlc(item["ticker"], period="2y")
        if df is None:
            continue
        r = judge(df)
        if r is None:
            continue
        n += 1
        if r["kind"]:
            groups[r["kind"]].append((item["symbol"], item["asset_class"], r))

    print(f"判定できた銘柄: {n}件 / 上昇中: {len(groups['up'])}件 / "
          f"転換(上向き): {len(groups['rev_up'])}件 / 転換(下向き): {len(groups['rev_down'])}件")

    print("\n--- 上昇中(50EMA傾きの小さい順=ゆっくり順) ---")
    for s, ac, r in sorted(groups["up"], key=lambda x: x[2]["slope50"]):
        print(f"{s:9s} {ac:8s} 50傾き={r['slope50']:+.1f}% 200傾き={r['slope200']:+.1f}% 50乖離={r['dev50']:+.1f}%")
    print("\n--- 転換 下降→上昇 ---")
    for s, ac, r in sorted(groups["rev_up"], key=lambda x: -x[2]["now50"]):
        print(f"{s:9s} {ac:8s} 以前50傾き={r['prior50']:+.1f}% 直近5日={r['now50']:+.2f}% 200傾き={r['slope200']:+.1f}%")
    print("\n--- 転換 上昇→下降 ---")
    for s, ac, r in sorted(groups["rev_down"], key=lambda x: x[2]["now50"]):
        print(f"{s:9s} {ac:8s} 以前50傾き={r['prior50']:+.1f}% 直近5日={r['now50']:+.2f}% 200傾き={r['slope200']:+.1f}%")


if __name__ == "__main__":
    main()
