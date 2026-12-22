"""
トレンド転換シグナルbot メインエントリポイント。

1. daily_scan.py で新規スクイーズ銘柄を検出し、あれば line_notify.py 経由でLINEに通知する
2. dashboard_update.py でダッシュボード用の判定を行い、Supabaseに保存する
   (失敗しても通知には影響しない)
GitHub Actions からはこのファイルを実行する。

実行:
  python3 main.py
"""

from daily_scan import run_daily_scan
from line_notify import format_touch_message, send_line_message
from dashboard_update import run_dashboard_update


def main():
    touched = run_daily_scan()

    if touched:
        message = format_touch_message(touched)
        send_line_message(message)
    else:
        print("新規スクイーズなし。通知はスキップします。")

    try:
        run_dashboard_update()
    except Exception as e:
        print(f"[ERROR] ダッシュボード更新に失敗: {e}")


if __name__ == "__main__":
    main()
    