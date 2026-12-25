"""ARKダッシュボード用の判定を行い、Supabaseの trend_dashboard に保存する。

判定の基準は dashboard_rules.py にまとめてある。
実行: python3 dashboard_update.py (毎朝の実行では main.py から呼ばれる)
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from dashboard_rules import judge
from ema_signal import fetch_ohlc

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

JST = timezone(timedelta(hours=9))
LABELS = {"up": "上昇中", "rev_up": "転換 下降→上昇", "rev_down": "転換 上昇→下降"}
NUMERIC = ("close", "ema20", "ema50", "ema200", "slope50", "slope200",
           "prior50", "now50", "dev50", "wick_pct", "zone_pos")


def run_dashboard_update() -> list[dict]:
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    watch = (client.table("trend_watchlist").select("symbol, ticker, asset_class")
             .eq("is_active", True).execute().data)

    now = datetime.now(JST)
    rows, judged = [], 0
    for w in watch:
        r = judge(fetch_ohlc(w["ticker"], period="2y"))
        if r is None:
            continue
        judged += 1
        if r["kind"] is None:
            continue
        row = {k: None if r[k] is None else round(float(r[k]), 4) for k in NUMERIC}
        row.update(symbol=w["symbol"], asset_class=w["asset_class"], kind=r["kind"],
                   up_months=int(r["up_months"]), wick_date=r["wick_date"],
                   screened_on=now.date().isoformat(), updated_at=now.isoformat())
        rows.append(row)

    # データ取得が大量に失敗した日は、前回の結果を残す
    if judged < len(watch) * 0.5:
        print(f"[WARN] 判定できた銘柄が少ないため保存しません({judged}/{len(watch)}件)")
        return []

    # 先に今回の分を保存し、その後で古い行を消す(途中で失敗しても空にならない)
    table = "trend_dashboard"
    if rows:
        client.table(table).upsert(rows, on_conflict="symbol").execute()
    client.table(table).delete().lt("updated_at", now.isoformat()).execute()

    print(f"ダッシュボード更新: 判定 {judged}件 / 保存 {len(rows)}件")
    for kind, label in LABELS.items():
        names = [r["symbol"] for r in rows if r["kind"] == kind]
        print(f"  {label}: {len(names)}件  {' '.join(names)}")
    return rows


if __name__ == "__main__":
    run_dashboard_update()