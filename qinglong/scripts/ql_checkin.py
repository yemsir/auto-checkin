"""青龙面板专用签到脚本（豆包 / 智谱清言 通用）。

青龙特性适配：
- 环境变量由青龙面板注入，字段名沿用 CHECKIN_* 前缀。
- 通知优先调用青龙内置的 notify.py（若存在），否则回退到本项目的 notify 模块。
- 多平台可在青龙「环境变量」里用 PLATFORM 区分，或复制多份脚本各配一套 CHECKIN_* 变量。

用法（青龙定时任务命令）：
    python3 /ql/scripts/auto-checkin/ql_checkin.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PLATFORM = os.environ.get("PLATFORM", "签到")
CHECKIN_URL = os.environ.get("CHECKIN_URL", "").strip()
CHECKIN_METHOD = os.environ.get("CHECKIN_METHOD", "POST").upper().strip()
CHECKIN_BODY = os.environ.get("CHECKIN_BODY", "").strip()
CHECKIN_COOKIE = os.environ.get("CHECKIN_COOKIE", "").strip()
CHECKIN_HEADERS = os.environ.get("CHECKIN_HEADERS", "").strip()
SUCCESS_KEYWORDS = [k.strip() for k in os.environ.get("SUCCESS_KEYWORDS", "成功,签到成功,领取成功,已领取").split(",") if k.strip()]
ALREADY_KEYWORDS = [k.strip() for k in os.environ.get("ALREADY_KEYWORDS", "已签到,今日已签,重复签到,已经签到,已领取").split(",") if k.strip()]
FAIL_KEYWORDS = [k.strip() for k in os.environ.get("FAIL_KEYWORDS", "失败,错误,未登录,登录过期,失效").split(",") if k.strip()]


def notify_ql(title, content):
    """优先用青龙内置通知，失败则回退。"""
    try:
        from notify import send as ql_send  # 青龙 /ql/scripts/notify.py

        ql_send(title, content)
        return True
    except Exception:  # noqa: BLE001
        pass
    try:
        import notify as local_notify

        local_notify.send(title, content)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[notify] 回退通知也失败: {exc}")
        return False


def judge(status, text):
    import json

    if 500 <= status < 600:
        return "UNCERTAIN", f"HTTP {status}"
    if not (200 <= status < 300):
        return "FAIL", f"HTTP {status}"
    for kw in ALREADY_KEYWORDS:
        if kw in text:
            return "ALREADY", kw
    for kw in FAIL_KEYWORDS:
        if kw in text:
            return "FAIL", kw
    for kw in SUCCESS_KEYWORDS:
        if kw in text:
            return "SUCCESS", kw
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            if obj.get("success") is True or obj.get("code") in (0, 200):
                return "SUCCESS", "JSON 成功字段"
    except (json.JSONDecodeError, TypeError):
        pass
    return "UNCERTAIN", "无法判定"


def main():
    import json
    import urllib.request

    print(f"[{PLATFORM}] 青龙签到启动")
    if not CHECKIN_URL:
        print("错误：未配置 CHECKIN_URL")
        sys.exit(1)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    if CHECKIN_COOKIE:
        headers["Cookie"] = CHECKIN_COOKIE
    if CHECKIN_HEADERS:
        try:
            headers.update(json.loads(CHECKIN_HEADERS))
        except json.JSONDecodeError:
            pass

    data = CHECKIN_BODY.encode("utf-8") if CHECKIN_BODY else None
    if data:
        headers.setdefault("Content-Type", "application/json; charset=utf-8")

    try:
        req = urllib.request.Request(CHECKIN_URL, data=data, headers=headers, method=CHECKIN_METHOD)
        with urllib.request.urlopen(req, timeout=20) as resp:
            status, text = resp.status, resp.read().decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001
        print(f"请求异常: {exc}")
        notify_ql(f"[{PLATFORM}] 签到异常", str(exc))
        sys.exit(1)

    result, detail = judge(status, text)
    print(f"结果: {result} - {detail}")
    print(f"响应: {text[:200]}")

    if result in ("SUCCESS", "ALREADY"):
        notify_ql(f"[{PLATFORM}] 签到完成", f"{result}: {detail}")
        sys.exit(0)
    elif result == "UNCERTAIN":
        notify_ql(f"[{PLATFORM}] 状态未知", f"需人工核查: {detail}")
        sys.exit(2)
    else:
        notify_ql(f"[{PLATFORM}] 签到失败", f"{detail}\n{text[:200]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
