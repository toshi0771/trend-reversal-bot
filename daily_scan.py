"""
日次スキャンのメイン処理(スクイーズ版)。

フロー:
  1. Supabase の trend_watchlist から監視対象銘柄を全件取得
  2. 各銘柄を yfinance で取得し、10・20・50EMAのスクイーズ判定(squeeze_signal.py)
  3. trend_signal_state の is_touched(=スクイーズ中か)と比較し、
     「False → True」に変わった銘柄だけを新規として検出
  4. trend_signal_state を更新
  5. 新規銘柄のリストを返す(LINE通知に渡す)

状態遷移のルール:
  - 前回 False → 今回 True  : 新規スクイーズ。通知対象。DBを True に更新。
  - 前回 True  → 今回 True  : 継続中。通知しない。
  - 前回 True  → 今回 False : 収束が解けた。DBを False に戻す(次回また通知できる)。
  - 前回 False → 今回 False : 何もしない。

注意: 状態の列は従来のリバーサル判定と同じ is_touched を流用している。
"""

import os
from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from supabase import create_client

from ema_signal import fetch_ohlc
# from ema_signal import judge_trend_reversal   # 旧: トレンド転換(リバーサル)判定。現在は使用停止
from squeeze_signal import judge_squeeze

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]


def load_watchlist(client) -> list[dict]:
    """trend_watchlist から is_active=true の銘柄を全件取得する。"""
    resp = client.table("trend_watchlist").select("symbol, ticker, asset_class").eq("is_active", True).execute()
    return resp.data


def load_signal_state(client) -> dict[str, bool]:
    """trend_signal_state から現在の状態を {symbol: is_touched} で取得する。"""
    resp = client.table("trend_signal_state").select("symbol, is_touched").execute()
    return {row["symbol"]: row["is_touched"] for row in resp.data}


def run_daily_scan() -> list[dict]:
    client = create_client(SUPABASE_URL, SUPABASE_KEY)

    watchlist = load_watchlist(client)
    prev_state = load_signal_state(client)
    print(f"監視対象: {len(watchlist)}件")

    newly_squeezed: list[dict] = []
    now = datetime.now(timezone.utc).isoformat()

    for item in watchlist:
        symbol = item["symbol"]
        ticker = item["ticker"]

        df = fetch_ohlc(ticker)
        if df is None:
            continue

        # latest = judge_trend_reversal(df)   # 旧: リバーサル判定
        latest = judge_squeeze(df)
        if latest is None:
            print(f"[SKIP] データ不足: {symbol}({ticker})")
            continue

        # current_touched = bool(latest["is_touched"])   # 旧
        current_touched = bool(latest["is_squeezed"])
        was_touched = prev_state.get(symbol, False)

        if current_touched and not was_touched:
            print(f"[NEW SQUEEZE] {symbol}")
            client.table("trend_signal_state").update({
                "is_touched": True,
                "last_touched_at": now,
                "last_checked_at": now,
            }).eq("symbol", symbol).execute()

            newly_squeezed.append({
                "symbol": symbol,
                "ticker": ticker,
                "asset_class": item["asset_class"],
                "close": float(latest["close"]),
                "ema10": float(latest["ema10"]),
                "ema20": float(latest["ema20"]),
                "ema50": float(latest["ema50"]),
                "spread_pct": float(latest["spread_pct"]),
            })

        elif not current_touched and was_touched:
            print(f"[RESET] {symbol}")
            client.table("trend_signal_state").update({
                "is_touched": False,
                "last_checked_at": now,
            }).eq("symbol", symbol).execute()

        else:
            client.table("trend_signal_state").update({
                "last_checked_at": now,
            }).eq("symbol", symbol).execute()

    print(f"新規スクイーズ: {len(newly_squeezed)}件")
    return newly_squeezed


if __name__ == "__main__":
    squeezed = run_daily_scan()
    for t in squeezed:
        print(f"  - {t['symbol']} ({t['asset_class']}) close={t['close']:.4f} 幅={t['spread_pct']:.2f}%")