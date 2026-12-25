"""ARKダッシュボードの判定ルール(日足)。

  up       : 上昇中           3ヶ月以上、ゆっくり上昇が続いている
  rev_up   : 転換 下降→上昇   直近の底値圏で下ひげが出た
  rev_down : 転換 上昇→下降   直近の高値圏で上ひげが出た

このファイルを直接実行すると、該当銘柄を表示するだけです(DBには書き込みません)。
  python3 dashboard_rules.py
"""

import pandas as pd

MIN_BARS = 250            # 200EMAの計算に必要な日数

# --- 上昇中 ---
MONTH = 21                # 1ヶ月 = 21営業日
UP_MIN_MONTHS = 3         # 50EMAが何ヶ月続けて上向きなら「上昇中」か
UP_MONTH_SLOPE_MIN = 0.0  # 直近3ヶ月の、50EMAの1ヶ月ごとの上昇率(%)の下限
UP_MONTH_SLOPE_MAX = 5.0  # 同じく上限(超えたら急騰とみなして除外)
UP_EMA200_SLOPE_MIN = 0.3 # 200EMAの1ヶ月の上昇率(%)の下限
UP_MAX_DEV50 = 8.0        # 価格と50EMAの乖離(%)の上限

# --- 転換(ひげ) ---
WICK_DAYS = 5             # 直近何日以内のひげを対象にするか
ZONE_DAYS = 60            # 底値圏・高値圏を測る期間(約3ヶ月)
ZONE_PCT = 15.0           # 60日の値幅の、下端(上端)から何%以内を底値圏(高値圏)とするか
WICK_RATIO_MIN = 0.5      # ひげが、その日の値幅の何割以上か
WICK_BODY_MIN = 1.5       # ひげが、実体の何倍以上か
RANGE_ATR_MIN = 0.8       # その日の値幅が、普段(14日平均)の何倍以上か


def find_wick(df: pd.DataFrame, ema50: pd.Series, side: str):
    """直近WICK_DAYS日から、底値圏の下ひげ(low)・高値圏の上ひげ(high)を探す。"""
    o, h, l, c = (df[k] for k in ("Open", "High", "Low", "Close"))
    prev = c.shift(1)
    tr = pd.concat([h - l, (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean().shift(1)
    last_close = c.iloc[-1]

    for back in range(1, WICK_DAYS + 1):   # 新しい日から順に見る
        i = len(df) - back
        rng = h.iloc[i] - l.iloc[i]
        if not rng > 0 or rng < RANGE_ATR_MIN * atr.iloc[i]:
            continue
        zone = df.iloc[i - ZONE_DAYS + 1:i + 1]
        top, bottom = zone["High"].max(), zone["Low"].min()
        body = abs(c.iloc[i] - o.iloc[i])

        if side == "low":
            wick = min(o.iloc[i], c.iloc[i]) - l.iloc[i]
            pos = (l.iloc[i] - bottom) / (top - bottom) * 100
            trend_ok = c.iloc[i] < ema50.iloc[i]     # 下げてきた後である
            alive = last_close >= min(o.iloc[i], c.iloc[i])  # その後、ひげの中に戻っていない
        else:
            wick = h.iloc[i] - max(o.iloc[i], c.iloc[i])
            pos = (top - h.iloc[i]) / (top - bottom) * 100
            trend_ok = c.iloc[i] > ema50.iloc[i]     # 上げてきた後である
            alive = last_close <= max(o.iloc[i], c.iloc[i])

        if (wick / rng >= WICK_RATIO_MIN and wick >= WICK_BODY_MIN * body
                and pos <= ZONE_PCT and trend_ok and alive):
            return {"wick_date": df.index[i].strftime("%Y-%m-%d"),
                    "wick_pct": wick / rng * 100, "zone_pos": pos}
    return None


def judge(df: pd.DataFrame):
    """最新日の判定。データ不足ならNone、該当なしなら kind=None を返す。"""
    if df is None:
        return None
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    if len(df) < MIN_BARS:
        return None

    close = df["Close"]
    ema20, ema50, ema200 = (close.ewm(span=n, adjust=False).mean() for n in (20, 50, 200))

    def slope(s, end, days):
        """end日前までのdays日間の変化率(%)"""
        return (s.iloc[-1 - end] / s.iloc[-1 - end - days] - 1) * 100

    monthly = [slope(ema50, MONTH * k, MONTH) for k in range(9)]  # 新しい月から順
    up_months = next((k for k, v in enumerate(monthly) if v <= 0), len(monthly))
    c, e20, e50, e200 = (float(s.iloc[-1]) for s in (close, ema20, ema50, ema200))

    r = {
        "close": c, "ema20": e20, "ema50": e50, "ema200": e200,
        "slope50": slope(ema50, 0, 20), "slope200": slope(ema200, 0, 20),
        "prior50": slope(ema50, 20, 20), "now50": slope(ema50, 0, 5),
        "dev50": (c / e50 - 1) * 100, "up_months": up_months,
        "wick_date": None, "wick_pct": None, "zone_pos": None, "kind": None,
    }

    # ひげは「直近の変化」なので、上昇中より優先する
    for kind, side in (("rev_up", "low"), ("rev_down", "high")):
        w = find_wick(df, ema50, side)
        if w and (r["wick_date"] is None or w["wick_date"] > r["wick_date"]):
            r.update(w, kind=kind)
    if r["kind"]:
        return r

    if (c > e50 > e200
            and up_months >= UP_MIN_MONTHS
            and all(UP_MONTH_SLOPE_MIN <= v <= UP_MONTH_SLOPE_MAX for v in monthly[:UP_MIN_MONTHS])
            and r["slope200"] >= UP_EMA200_SLOPE_MIN
            and r["dev50"] <= UP_MAX_DEV50):
        r["kind"] = "up"
    return r


def preview():
    import os
    from pathlib import Path
    from dotenv import load_dotenv
    from supabase import create_client
    from ema_signal import fetch_ohlc

    load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    watch = (client.table("trend_watchlist").select("symbol, ticker, asset_class")
             .eq("is_active", True).execute().data)

    hits, judged = {"up": [], "rev_up": [], "rev_down": []}, 0
    for w in watch:
        r = judge(fetch_ohlc(w["ticker"], period="2y"))
        if r is None:
            continue
        judged += 1
        if r["kind"]:
            hits[r["kind"]].append((w["symbol"], r))

    print(f"\n監視 {len(watch)}件 / 判定できた {judged}件")
    print(f"\n■ 上昇中(3ヶ月以上): {len(hits['up'])}件")
    for s, r in sorted(hits["up"], key=lambda x: -x[1]["up_months"]):
        m = "9ヶ月以上" if r["up_months"] >= 9 else f"{r['up_months']}ヶ月"
        print(f"  {s:10s} 継続 {m}  50EMA傾き {r['slope50']:+.1f}%  乖離 {r['dev50']:+.1f}%")
    for kind, label, zone in (("rev_up", "転換 下降→上昇(底値圏の下ひげ)", "底値から"),
                              ("rev_down", "転換 上昇→下降(高値圏の上ひげ)", "高値から")):
        print(f"\n■ {label}: {len(hits[kind])}件")
        for s, r in sorted(hits[kind], key=lambda x: x[1]["wick_date"], reverse=True):
            print(f"  {s:10s} {r['wick_date']}  ひげ {r['wick_pct']:.0f}%  {zone} {r['zone_pos']:.0f}%")


if __name__ == "__main__":
    preview()