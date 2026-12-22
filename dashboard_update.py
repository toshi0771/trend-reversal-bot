"""
ダッシュボード用の判定を行い、結果を trend_dashboard に保存する。
全監視銘柄を判定し、「上昇中」「転換(上向き)」「転換(下向き)」に該当した銘柄だけを保存する。
毎回、前日までの結果は消して入れ替える。
"""
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from supabase import create_client

from ema_signal import fetch_ohlc

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

# --- しきい値(50EMAと200EMAの傾きを軸に、厳しめ) ---
UP_EMA50_SLOPE_MIN = 0.5     # 上昇中: 50EMAの20日傾き(%)の下限
UP_EMA50_SLOPE_MAX = 4.0     # 上昇中: 同上限(急騰は除く)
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
    return dict(kind=kind, close=close, ema20=v20, ema50=v50, ema200=v200,
                slope50=slope50, slope200=slope200, prior50=prior50, now50=now50, dev50=dev50)


def run_dashboard_update() -> int:
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    watch = (client.table("trend_watchlist").select("symbol, ticker, asset_class")
             .eq("is_active", True).execute().data)

    today = datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()
    rows, judged = [], 0
    for item in watch:
        df = fetch_ohlc(item["ticker"], period="2y")
        if df is None:
            continue
        r = judge(df)
        if r is None:
            continue
        judged += 1
        if r["kind"]:
            row = {k: (round(float(v), 4) if k != "kind" else v) for k, v in r.items()}
            row.update(symbol=item["symbol"], asset_class=item["asset_class"], screened_on=today)
            rows.append(row)

    print(f"ダッシュボード判定: 対象{len(watch)}件 / 判定できた{judged}件 / 該当{len(rows)}件")
    if judged < len(watch) * 0.5:
        print("[WARN] 判定できた銘柄が少なすぎるため、保存をスキップします")
        return 0

    client.table("trend_dashboard").delete().neq("symbol", "").execute()
    if rows:
        client.table("trend_dashboard").insert(rows).execute()
    for kind, label in (("up", "上昇中"), ("rev_up", "転換(上向き)"), ("rev_down", "転換(下向き)")):
        names = [r["symbol"] for r in rows if r["kind"] == kind]
        print(f"  {label}: {len(names)}件 {names}")
    return len(rows)


if __name__ == "__main__":
    run_dashboard_update()

    