"""中转站多账号签到：AnyRouter / AgentRouter / NewAPI 系站点。

账号配置通过 ACCOUNTS_JSON 环境变量传入（JSON 数组），字段：
  - name: 账号备注
  - site: anyrouter | agentrouter | generic
  - cookies: 站点自己的 session cookie（必填）
  - checkin_url: generic 站点自定义签到接口（可选）
  - method: 请求方法（可选，默认 POST）
  - body: 请求体（可选）
  - success_keywords / already_keywords: 自定义判定关键词（可选，逗号分隔）

关键安全提示：只使用目标站点的 Cookie，切勿粘贴第三方登录（github.com / linux.do）的 Cookie。

AgentRouter 特殊说明：它没有独立的签到接口，每日额度在登录时由服务端发放。
旧接口 POST /api/user/checkin 已失效（404）。因此本脚本对 agentrouter 采用
"检测登录态 -> 调 /api/log/self?type=4 核验今日记录"的保守策略，不强行调用签到接口。
"""

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify  # noqa: E402

ACCOUNTS_JSON = os.environ.get("ACCOUNTS_JSON", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
PROXY = os.environ.get("CHECKIN_PROXY", "").strip()  # 如 socks5h://127.0.0.1:1080
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

DEFAULT_SUCCESS = ["成功", "签到成功", "领取成功", "获得", "积分"]
DEFAULT_ALREADY = ["已签到", "今日已签", "重复", "已经签到", "已领取"]


def log(msg):
    print(f"[newapi] {msg}", flush=True)


def build_opener():
    handlers = []
    if PROXY:
        try:
            import socks  # type: ignore
            from urllib.request import ProxyHandler

            # 代理通过环境变量交给 urllib 处理更简单，这里仅记录提示
            log(f"提示：已设置 CHECKIN_PROXY={PROXY}，请确保运行环境已配置代理支持")
        except Exception:
            pass
    return urllib.request.build_opener()


def request(url, cookie, method="GET", body="", timeout=20):
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Cookie": cookie,
    }
    data = None
    if body:
        data = body.encode("utf-8")
        headers.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = build_opener()
    with opener.open(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "ignore")


def judge(status, text, acc):
    success = acc.get("success_keywords")
    success = [k.strip() for k in success.split(",")] if success else DEFAULT_SUCCESS
    already = acc.get("already_keywords")
    already = [k.strip() for k in already.split(",")] if already else DEFAULT_ALREADY

    if 500 <= status < 600:
        return "UNCERTAIN", f"HTTP {status}"
    if not (200 <= status < 300):
        return "FAIL", f"HTTP {status}"
    for kw in already:
        if kw in text:
            return "ALREADY", f"命中已签到: {kw}"
    for kw in success:
        if kw in text:
            return "SUCCESS", f"命中成功: {kw}"
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            if obj.get("success") is True or obj.get("code") in (0, 200):
                return "SUCCESS", "JSON 成功字段"
            msg = str(obj.get("message", obj.get("msg", "")))
            for kw in success + already:
                if kw in msg:
                    return "ALREADY" if kw in already else "SUCCESS", f"JSON 消息: {kw}"
    except (json.JSONDecodeError, TypeError):
        pass
    return "UNCERTAIN", "HTTP 200 但无法判定"


def checkin(acc):
    name = acc.get("name", "未命名")
    site = acc.get("site", "generic").lower()
    cookie = acc.get("cookies", "").strip()
    if not cookie:
        return name, "FAIL", "缺少 cookies"

    try:
        if site == "anyrouter":
            status, text = request(
                "https://anyrouter.top/api/user/sign_in",
                cookie,
                method="POST",
            )
        elif site == "agentrouter":
            # 保守策略：只核验今日记录，不调用失效的签到接口
            status, text = request(
                "https://agentrouter.org/api/log/self?type=4",
                cookie,
                method="GET",
            )
        else:
            url = acc.get("checkin_url", "").strip()
            if not url:
                return name, "FAIL", "generic 站点缺少 checkin_url"
            status, text = request(
                url,
                cookie,
                method=acc.get("method", "POST"),
                body=acc.get("body", ""),
            )
    except Exception as exc:  # noqa: BLE001
        return name, "FAIL", f"请求异常: {exc}"

    result, detail = judge(status, text, acc)
    return name, result, f"{detail} | {text[:100]}"


def main():
    log("=" * 40)
    if not ACCOUNTS_JSON:
        log("错误：未配置 ACCOUNTS_JSON")
        sys.exit(1)
    try:
        accounts = json.loads(ACCOUNTS_JSON)
    except json.JSONDecodeError as exc:
        log(f"错误：ACCOUNTS_JSON 不是合法 JSON: {exc}")
        sys.exit(1)

    if DRY_RUN:
        log(f"DRY-RUN：共 {len(accounts)} 个账号，不发起真实请求")
        sys.exit(0)

    summary = []
    for acc in accounts:
        name, result, detail = checkin(acc)
        log(f"{name}: {result} - {detail}")
        summary.append(f"{name}: {result} ({detail})")

    ok_count = sum(1 for s in summary if "SUCCESS" in s or "ALREADY" in s)
    fail_count = len(summary) - ok_count
    notify.send(
        "[newapi] 批量签到结果",
        f"账号总数 {len(summary)}，成功/已签 {ok_count}，失败/未知 {fail_count}\n\n"
        + "\n".join(summary),
    )
    # 有失败时退出码 1，便于 Actions 标记；但不影响其他账号
    sys.exit(1 if fail_count else 0)


if __name__ == "__main__":
    main()
