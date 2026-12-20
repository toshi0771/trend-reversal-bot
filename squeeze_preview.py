"""スクイーズ(10・20・50EMAの収束)の件数確認用。通知もDB更新もしない。"""
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from ema_signal import fetch_ohlc

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

THRESHOLDS = [1, 2, 3, 4, 5]   # 件数を数える%
SHOW_PCT = 5                   # この%以内の銘柄を一覧で表示


def calc_spread_pct(df):
    """(最大EMA - 最小EMA) / 終値 * 100 を返す。データ不足ならNone。"""
    if len(df) < 60:
        return None
    close = df["Close"]
    emas = [close.ewm(span=n, adjust=False).mean().iloc[-1] for n in (10, 20, 50)]
    return (max(emas) - min(emas)) / close.iloc[-1] * 100


def main():
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rows = (client.table("trend_watchlist")
            .select("symbol, ticker, asset_class")
            .eq("is_active", True).execute().data)
    print(f"監視対象: {len(rows)}件")

    results = []
    for item in rows:
        df = fetch_ohlc(item["ticker"])
        if df is None:
            continue
        spread = calc_spread_pct(df)
        if spread is None:
            continue
        results.append((item["symbol"], item["asset_class"], spread))

    print(f"判定できた銘柄: {len(results)}件")
    for t in THRESHOLDS:
        n = sum(1 for _, _, s in results if s <= t)
        print(f"  {t}%以内: {n}件")

    print(f"\n--- {SHOW_PCT}%以内の銘柄(幅が狭い順) ---")
    for symbol, ac, s in sorted(results, key=lambda x: x[2]):
        if s <= SHOW_PCT:
            print(f"{symbol:10s} {ac:8s} 幅={s:.2f}%")


if __name__ == "__main__":
    main()
