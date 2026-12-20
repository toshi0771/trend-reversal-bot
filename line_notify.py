"""
LINE Messaging API でスクイーズ(EMA収束)シグナルをpush通知するモジュール。

前提:
  - .env に LINE_CHANNEL_ACCESS_TOKEN と LINE_USER_ID を設定しておくこと
  - 対象ユーザー(LINE_USER_ID)がこのMessaging APIチャネルの
    公式アカウントを友だち追加済みであること

実行:
  pip install requests python-dotenv
  python3 line_notify.py   # 単体テスト実行(ダミーメッセージ送信)
"""

import os
from pathlib import Path

import requests
from dotenv import load_dotenv

from squeeze_signal import SQUEEZE_PCT

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

LINE_CHANNEL_ACCESS_TOKEN = os.environ["LINE_CHANNEL_ACCESS_TOKEN"]
LINE_USER_ID = os.environ["LINE_USER_ID"]

LINE_PUSH_API = "https://api.line.me/v2/bot/message/push"


def send_line_message(text: str) -> bool:
    """LINEにテキストメッセージをpush送信する。成功時True。"""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}",
    }
    payload = {
        "to": LINE_USER_ID,
        "messages": [{"type": "text", "text": text}],
    }

    r = requests.post(LINE_PUSH_API, headers=headers, json=payload, timeout=15)

    if r.status_code == 200:
        print("[OK] LINE通知を送信しました")
        return True
    else:
        print(f"[ERROR] LINE通知失敗: {r.status_code} {r.text}")
        return False


def format_touch_message(touched: list[dict]) -> str:
    """新規スクイーズ銘柄のリストをLINE通知用テキストに整形する(幅の狭い順)。"""
    if not touched:
        return ""

    items = sorted(touched, key=lambda t: t["spread_pct"])
    lines = [
        f"📉 スクイーズ検出 ({len(items)}件)",
        f"10・20・50EMAが終値の{SQUEEZE_PCT:g}%以内に収束",
        "",
    ]
    for t in items:
        lines.append(
            f"■ {t['symbol']} ({t['asset_class']})\n"
            f"  終値: {t['close']:.4f} / 幅: {t['spread_pct']:.2f}%"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    # 単体テスト: ダミーメッセージ送信
    send_line_message("EMA Bot: 通知テストです。このメッセージが届けば連携成功です。")
    