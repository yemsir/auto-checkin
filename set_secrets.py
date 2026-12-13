#!/usr/bin/env python3
"""通过 GitHub REST API 写入仓库 Actions Secrets（值不明文落盘、不打印）。

用法：
  # 0) 先自测写入链路（写入临时 secret 后立即删除）
  python set_secrets.py --probe

  # 1) 从抓包得到的 cURL 一键解析并写入豆包 secrets（推荐）
  python set_secrets.py --curl curl.txt --platform doubao

  # 2) 从 JSON 文件写入任意 secrets
  python set_secrets.py --json secrets.json

token 从环境变量 GITHUB_TOKEN 读取。
"""
import argparse
import base64
import json
import os
import re
import shlex
import sys
import urllib.request
import urllib.error

OWNER = "yemsir"
REPO = "auto-checkin"
API = "https://api.github.com"
UA = "auto-checkin-set-secrets/1.0"

# 豆包 cURL 解析结果 -> 仓库 secret 名称
DOUBAO_MAP = {
    "url":        "DOUBAO_CHECKIN_URL",
    "cookie":     "DOUBAO_COOKIE",
    "method":     "DOUBAO_CHECKIN_METHOD",
    "body":       "DOUBAO_CHECKIN_BODY",
    "headers":    "DOUBAO_CHECKIN_HEADERS",
}


def _req(method, path, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": UA,
    }
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    return urllib.request.urlopen(req, timeout=25)


def get_public_key(token):
    r = _req("GET", f"/repos/{OWNER}/{REPO}/actions/secrets/public-key", token)
    return json.load(r)  # {key_id, key(base64)}


def encrypt_value(key_b64, value):
    from nacl.public import PublicKey, SealedBox
    pk = PublicKey(base64.b64decode(key_b64))
    return base64.b64encode(SealedBox(pk).encrypt(value.encode("utf-8"))).decode("ascii")


def set_secret(token, name, value, pubkey=None):
    if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name):
        raise ValueError(f"非法 secret 名称（须大写字母/数字/下划线，且不以数字开头）: {name}")
    pubkey = pubkey or get_public_key(token)
    payload = {
        "encrypted_value": encrypt_value(pubkey["key"], value),
        "key_id": pubkey["key_id"],
    }
    # 名称也做 URL 编码，稳健起见
    from urllib.parse import quote
    _req("PUT", f"/repos/{OWNER}/{REPO}/actions/secrets/{quote(name, safe='')}", token, payload)
    return name


def delete_secret(token, name):
    from urllib.parse import quote
    try:
        _req("DELETE", f"/repos/{OWNER}/{REPO}/actions/secrets/{quote(name, safe='')}", token)
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def list_secrets(token):
    r = _req("GET", f"/repos/{OWNER}/{REPO}/actions/secrets", token)
    return json.load(r).get("secrets", [])


def parse_curl(text):
    """把 'Copy as cURL (bash)' 文本解析成 {url, cookie, method, body, headers:{}}"""
    text = text.strip().replace("\\\n", " ")
    try:
        parts = shlex.split(text)
    except ValueError:
        # cURL 里偶尔有未闭合引号，退化处理
        text = text.replace('"', "'")
        parts = shlex.split(text, posix=True)
    url = None
    cookie = None
    body = None
    method = None
    headers = {}
    i = 0
    while i < len(parts):
        p = parts[i]
        low = p.lower()
        if low in ("-h", "--header") and i + 1 < len(parts):
            h = parts[i + 1]
            if ":" in h:
                k, v = h.split(":", 1)
                v = v.strip()
                if k.strip().lower() == "cookie":
                    cookie = v
                else:
                    headers[k.strip()] = v
            i += 2
        elif low in ("-b", "--cookie") and i + 1 < len(parts):
            cookie = parts[i + 1]
            i += 2
        elif low in ("-x", "--request") and i + 1 < len(parts):
            method = parts[i + 1].upper()
            i += 2
        elif low in ("-d", "--data", "--data-raw", "--data-binary") and i + 1 < len(parts):
            body = parts[i + 1]
            method = method or "POST"
            i += 2
        elif low == "--url" and i + 1 < len(parts):
            url = parts[i + 1]
            i += 2
        elif p.startswith("http://") or p.startswith("https://"):
            url = p
            i += 1
        else:
            i += 1
    if not url:
        raise ValueError("cURL 里没找到 URL")
    return {
        "url": url,
        "cookie": cookie or "",
        "method": method or ("POST" if body else "GET"),
        "body": body or "",
        "headers": headers,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token-env", default="GITHUB_TOKEN", help="存放 token 的环境变量名")
    ap.add_argument("--probe", action="store_true", help="自测写入链路：写入临时 secret 后删除")
    ap.add_argument("--curl", help="保存 cURL 文本的文件")
    ap.add_argument("--platform", choices=["doubao"], default="doubao")
    ap.add_argument("--json", help="保存 {SECRET_NAME: value, ...} 的 JSON 文件")
    ap.add_argument("--dry-run", action="store_true", help="只解析不写入")
    args = ap.parse_args()

    token = os.environ.get(args.token_env, "").strip()
    if not token and not args.dry_run:
        print(f"缺少环境变量 {args.token_env}", file=sys.stderr)
        sys.exit(2)

    if args.probe:
        name = "PROBE_TEMP_DELETE_ME"
        pub = get_public_key(token)
        set_secret(token, name, "probe", pub)
        names = [s["name"] for s in list_secrets(token)]
        ok = name in names
        delete_secret(token, name)
        print(json.dumps({"probe_write_ok": ok, "key_id": pub["key_id"]}, ensure_ascii=False))
        return

    values = {}
    if args.curl:
        with open(args.curl, encoding="utf-8") as f:
            parsed = parse_curl(f.read())
        if args.platform == "doubao":
            values[DOUBAO_MAP["url"]] = parsed["url"]
            if parsed["cookie"]:
                values[DOUBAO_MAP["cookie"]] = parsed["cookie"]
            values[DOUBAO_MAP["method"]] = parsed["method"]
            if parsed["body"]:
                values[DOUBAO_MAP["body"]] = parsed["body"]
            if parsed["headers"]:
                values[DOUBAO_MAP["headers"]] = json.dumps(parsed["headers"], ensure_ascii=False)
        summary = {
            "url": parsed["url"],
            "cookie_len": len(parsed["cookie"]),
            "method": parsed["method"],
            "body_len": len(parsed["body"]),
            "header_keys": list(parsed["headers"].keys()),
        }
        print("cURL 解析结果（Cookie 已脱敏）:", json.dumps(summary, ensure_ascii=False))
    elif args.json:
        with open(args.json, encoding="utf-8") as f:
            values = json.load(f)
    else:
        ap.error("需指定 --curl / --json / --probe 之一")

    if args.dry_run:
        print("dry-run，要写入的 secret 名称:", list(values.keys()))
        return

    pub = get_public_key(token)
    written = []
    for name, val in values.items():
        if val is None or val == "":
            continue
        set_secret(token, name, str(val), pub)
        written.append(name)

    names = {s["name"] for s in list_secrets(token)}
    verify = {n: (n in names) for n in written}
    print(json.dumps({"written": written, "verified_exists": verify}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
