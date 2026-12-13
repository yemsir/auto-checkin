"""通用 HTTP 签到引擎：配置驱动，豆包 / 智谱清言 / 任意纯接口平台共用。

设计原则：
- 凭据、接口地址、请求体、判定关键词全部走环境变量，平台改版只改配置不改代码。
- 幂等：识别"今日已签到"类响应并视为成功，重复运行不会报错。
- 回读优先：可选配置 VERIFY_URL，签到后再读一次状态确认。
- 已知不确定（HTTP 5xx）不自动判定成功，交给补跑策略处理。
- 日志脱敏，Cookie/Token 不进输出。
"""

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify  # noqa: E402


# ---- 环境配置 ----
PLATFORM = os.environ.get("PLATFORM", "checkin")
CHECKIN_URL = os.environ.get("CHECKIN_URL", "").strip()
CHECKIN_METHOD = os.environ.get("CHECKIN_METHOD", "POST").upper().strip()
CHECKIN_BODY = os.environ.get("CHECKIN_BODY", "").strip()
CHECKIN_COOKIE = os.environ.get("CHECKIN_COOKIE", "").strip()
CHECKIN_HEADERS = os.environ.get("CHECKIN_HEADERS", "").strip()  # JSON 字符串
VERIFY_URL = os.environ.get("VERIFY_URL", "").strip()
VERIFY_COOKIE = os.environ.get("VERIFY_COOKIE", CHECKIN_COOKIE).strip()
SUCCESS_KEYWORDS = os.environ.get("SUCCESS_KEYWORDS", "成功,签到成功,领取成功,已领取").split(",")
ALREADY_KEYWORDS = os.environ.get("ALREADY_KEYWORDS", "已签到,今日已签,重复签到,已经签到").split(",")
FAIL_KEYWORDS = os.environ.get("FAIL_KEYWORDS", "失败,错误,未登录,登录过期,token失效, Invalid").split(",")
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"

SUCCESS_KEYWORDS = [k.strip() for k in SUCCESS_KEYWORDS if k.strip()]
ALREADY_KEYWORDS = [k.strip() for k in ALREADY_KEYWORDS if k.strip()]
FAIL_KEYWORDS = [k.strip() for k in FAIL_KEYWORDS if k.strip()]


def log(msg):
    print(f"[{PLATFORM}] {msg}", flush=True)


def build_headers():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    }
    if CHECKIN_COOKIE:
        headers["Cookie"] = CHECKIN_COOKIE
    if CHECKIN_HEADERS:
        try:
            extra = json.loads(CHECKIN_HEADERS)
            if isinstance(extra, dict):
                headers.update(extra)
        except json.JSONDecodeError:
            log("警告：CHECKIN_HEADERS 不是合法 JSON，已忽略")
    return headers


def request(url, method, body, headers, timeout=20):
    data = None
    if body:
        # 若 body 看起来是 JSON，设置 Content-Type
        try:
            json.loads(body)
            headers = dict(headers)
            headers.setdefault("Content-Type", "application/json; charset=utf-8")
        except (json.JSONDecodeError, TypeError):
            headers = dict(headers)
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        data = body.encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "ignore")


def judge(status, text):
    """返回 (结果码, 说明)。结果码: SUCCESS / ALREADY / FAIL / UNCERTAIN"""
    # HTTP 5xx：服务端可能已处理，不自动判成功
    if 500 <= status < 600:
        return "UNCERTAIN", f"HTTP {status}，服务端状态未知"

    if not (200 <= status < 300):
        return "FAIL", f"HTTP {status}"

    # 命中"已签到"关键词 —— 幂等成功
    for kw in ALREADY_KEYWORDS:
        if kw in text:
            return "ALREADY", f"命中已签到关键词: {kw}"

    # 命中失败关键词优先于成功关键词（避免"签到失败"被"签到"误判）
    for kw in FAIL_KEYWORDS:
        if kw in text:
            return "FAIL", f"命中失败关键词: {kw}"

    # 命中成功关键词
    for kw in SUCCESS_KEYWORDS:
        if kw in text:
            return "SUCCESS", f"命中成功关键词: {kw}"

    # 尝试解析 JSON 中的常见成功字段
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            for key in ("code", "status", "success", "ret", "errno"):
                val = obj.get(key)
                if val in (0, 200, True, "0", "success", "ok"):
                    return "SUCCESS", f"JSON 字段 {key}={val}"
                if val in (1, False, "fail", "error") and key in ("success", "status"):
                    return "FAIL", f"JSON 字段 {key}={val}"
            msg = str(obj.get("message", obj.get("msg", obj.get("data", ""))))
            for kw in SUCCESS_KEYWORDS:
                if kw in msg:
                    return "SUCCESS", f"JSON 消息命中: {kw}"
    except (json.JSONDecodeError, TypeError):
        pass

    # 200 但无法判定 —— 交回读或视为不确定
    return "UNCERTAIN", "HTTP 200 但响应无法判定"


def verify():
    """可选回读：确认签到状态真的生效。返回 (ok, 说明)。"""
    if not VERIFY_URL:
        return None, "未配置 VERIFY_URL，跳过回读"
    headers = dict(build_headers())
    if VERIFY_COOKIE:
        headers["Cookie"] = VERIFY_COOKIE
    try:
        status, text = request(VERIFY_URL, "GET", "", headers)
        # 回读阶段：出现已签到/成功类关键词即确认
        for kw in ALREADY_KEYWORDS + SUCCESS_KEYWORDS:
            if kw in text:
                return True, f"回读确认: {kw}"
        return False, f"回读未确认 (HTTP {status}): {text[:120]}"
    except Exception as exc:  # noqa: BLE001
        return False, f"回读异常: {exc}"


def main():
    log("=" * 40)
    if DRY_RUN:
        log("DRY-RUN 模式：仅打印配置，不发起真实请求")
        log(f"URL={CHECKIN_URL or '(未配置)'}")
        log(f"METHOD={CHECKIN_METHOD}")
        log(f"BODY={CHECKIN_BODY[:200] or '(空)'}")
        log(
            "COOKIE="
            + (f"已配置({len(CHECKIN_COOKIE)}字符)" if CHECKIN_COOKIE else "(未配置)")
        )
        if not CHECKIN_URL:
            log("提示：填好 CHECKIN_URL 后重新演练即可看到完整判定流程")
        sys.exit(0)

    if not CHECKIN_URL:
        log("错误：未配置 CHECKIN_URL，请在 Secrets 中填写签到接口地址")
        sys.exit(1)

    headers = build_headers()
    try:
        status, text = request(CHECKIN_URL, CHECKIN_METHOD, CHECKIN_BODY, headers)
    except Exception as exc:  # noqa: BLE001
        log(f"请求异常: {exc}")
        notify.send(f"[{PLATFORM}] 签到异常", f"请求失败：{exc}")
        sys.exit(1)

    result, detail = judge(status, text)
    log(f"判定结果: {result} - {detail}")
    log(f"响应片段: {text[:200]}")

    # 回读确认（仅对 SUCCESS 做增强校验）
    if result == "SUCCESS":
        verified, vdetail = verify()
        if verified is False:
            log(f"警告：{vdetail}，但签到请求本身已成功")
        elif verified is True:
            log(vdetail)

    if result in ("SUCCESS", "ALREADY"):
        notify.send(f"[{PLATFORM}] 签到完成", f"结果：{result}\n详情：{detail}")
        sys.exit(0)
    elif result == "UNCERTAIN":
        notify.send(f"[{PLATFORM}] 签到状态未知", f"需人工核查。\n{detail}\n响应：{text[:200]}")
        sys.exit(2)
    else:
        notify.send(f"[{PLATFORM}] 签到失败", f"{detail}\n响应：{text[:200]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
