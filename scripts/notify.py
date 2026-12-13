"""通知模块：Server酱 / PushPlus / 企业微信 / 钉钉 / Telegram / Bark / 自定义 Webhook.

只依赖 Python 标准库。渠道通过环境变量开启，未配置的渠道自动跳过。
所有请求失败都只告警、不抛出，避免影响签到主流程。
"""

import json
import os
import urllib.parse
import urllib.request


def _post(url, payload, headers=None, timeout=15):
    """发送 JSON POST，返回 (ok, 响应文本)。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json; charset=utf-8"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return True, resp.read().decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001 - 通知失败不应中断签到
        return False, str(exc)


def _get(url, timeout=15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return True, resp.read().decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def send(title, content):
    """按已配置的渠道推送通知，返回各渠道结果字典。"""
    results = {}
    text = f"{title}\n\n{content}"

    # Server酱 (sct.ftqq.com / sc.ftqq.com)，sendkey 填在 SERVERCHAN_SCKEY
    sckey = os.environ.get("SERVERCHAN_SCKEY", "").strip()
    if sckey:
        base = "https://sctapi.ftqq.com" if sckey.startswith("SCT") else "https://sc.ftqq.com"
        results["serverchan"] = _post(
            f"{base}/{sckey}.send",
            {"title": title, "desp": content},
        )

    # PushPlus，token 填在 PUSHPLUS_TOKEN
    pushplus = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    if pushplus:
        results["pushplus"] = _post(
            "https://www.pushplus.plus/send",
            {"token": pushplus, "title": title, "content": content, "template": "txt"},
        )

    # 企业微信机器人，完整 webhook URL 填在 WECOM_WEBHOOK
    wecom = os.environ.get("WECOM_WEBHOOK", "").strip()
    if wecom:
        results["wecom"] = _post(
            wecom,
            {"msgtype": "text", "text": {"content": text}},
        )

    # 钉钉机器人，完整 webhook URL 填在 DINGTALK_WEBHOOK
    ding = os.environ.get("DINGTALK_WEBHOOK", "").strip()
    if ding:
        results["dingtalk"] = _post(
            ding,
            {"msgtype": "text", "text": {"content": text}},
        )

    # Telegram Bot，TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        results["telegram"] = _get(
            "https://api.telegram.org/bot{}/sendMessage?{}".format(
                tg_token,
                urllib.parse.urlencode({"chat_id": tg_chat, "text": text}),
            )
        )

    # Bark (iOS)，BARK_URL 形如 https://api.day.app/你的key
    bark = os.environ.get("BARK_URL", "").strip().rstrip("/")
    if bark:
        results["bark"] = _get(
            "{}/{}?{}".format(
                bark,
                urllib.parse.quote(title),
                urllib.parse.urlencode({"body": content}),
            )
        )

    # 自定义 Webhook，POST JSON，CUSTOM_WEBHOOK
    custom = os.environ.get("CUSTOM_WEBHOOK", "").strip()
    if custom:
        results["custom"] = _post(
            custom,
            {"title": title, "content": content, "text": text},
        )

    return results


if __name__ == "__main__":
    # 本地自测：python notify.py "测试标题" "测试内容"
    import sys

    t = sys.argv[1] if len(sys.argv) > 1 else "通知测试"
    c = sys.argv[2] if len(sys.argv) > 2 else "这是一条来自 auto-checkin 的测试消息"
    print(json.dumps(send(t, c), ensure_ascii=False, indent=2))
