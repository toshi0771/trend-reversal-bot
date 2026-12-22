"""スクイーズ判定: 10・20・50EMAの幅が終値の一定%以内に収束した状態を検出する。"""

from typing import Optional

import pandas as pd

SQUEEZE_PCT = 1.0          # しきい値(%)。件数を見て変更できる
EMA_SPANS = (10, 20, 50)   # 使うEMA


def judge_squeeze(df: pd.DataFrame, threshold_pct: float = SQUEEZE_PCT) -> Optional[pd.Series]:
    """(最大EMA - 最小EMA) / 終値 * 100 がしきい値以内ならis_squeezed=True。"""
    if len(df) < 60:
        return None

    close = df["Close"]
    emas = {n: close.ewm(span=n, adjust=False).mean().iloc[-1] for n in EMA_SPANS}
    last_close = close.iloc[-1]
    spread_pct = (max(emas.values()) - min(emas.values())) / last_close * 100

    return pd.Series({
        "close": last_close,
        "ema10": emas[10],
        "ema20": emas[20],
        "ema50": emas[50],
        "spread_pct": spread_pct,
        "is_squeezed": bool(spread_pct <= threshold_pct),
    })
