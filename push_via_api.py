#!/usr/bin/env python3
"""通过 GitHub REST API 创建仓库并上传 auto-checkin 全部文件。

全程只依赖 api.github.com（稳定可达），不依赖 github.com 主站 / git push。
适合主站不通但 API 通的网络环境。

用法:
    GITHUB_TOKEN=ghp_xxx python push_via_api.py
    GITHUB_TOKEN=ghp_xxx PRIVATE=true REPO_NAME=my-checkin python push_via_api.py

Token 需要 repo 权限（含 workflow）。
"""
import os
import sys
import json
import base64
import time
import urllib.parse
import urllib.request
import urllib.error
import pathlib

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
ROOT = pathlib.Path(__file__).resolve().parent
REPO = os.environ.get("REPO_NAME", "auto-checkin")
PRIVATE = os.environ.get("PRIVATE", "false").lower() == "true"

SKIP_DIRS = {".git", "__pycache__", ".workbuddy", "node_modules"}


def req(method, path, data=None):
    url = API + path
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "auto-checkin-push",
    }
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {}), resp.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            err = json.loads(raw)
        except Exception:
            err = {"message": raw.decode("utf-8", "replace")[:200]}
        return e.code, err, e.headers
    except Exception as e:
        return 0, {"message": str(e)}, {}


def main():
    if not TOKEN:
        print("错误：请先设置 GITHUB_TOKEN 环境变量")
        sys.exit(1)

    status, user, _ = req("GET", "/user")
    if status != 200:
        print(f"Token 无效或网络错误: HTTP {status} {user.get('message', '')}")
        sys.exit(1)
    owner = user["login"]
    print(f"认证成功: {owner}")

    status, repo, _ = req("GET", f"/repos/{owner}/{REPO}")
    if status == 200:
        print(f"仓库已存在: {repo['html_url']}")
    elif status == 404:
        status, repo, _ = req("POST", "/user/repos", {
            "name": REPO,
            "private": PRIVATE,
            "description": "多平台大模型自动签到 - GitHub Actions 工作流",
            "auto_init": False,
        })
        if status not in (200, 201):
            print(f"创建仓库失败: HTTP {status} {repo.get('message', '')}")
            sys.exit(1)
        print(f"仓库已创建: {repo['html_url']}")
    else:
        print(f"检查仓库失败: HTTP {status} {repo.get('message', '')}")
        sys.exit(1)

    files = []
    for p in sorted(ROOT.rglob("*")):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.parts):
            files.append(p)
    print(f"\n待上传 {len(files)} 个文件：")
    for p in files:
        print(f"  - {p.relative_to(ROOT).as_posix()}")

    ok = 0
    print("\n开始上传：")
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        content = base64.b64encode(p.read_bytes()).decode("ascii")
        # 路径中的中文/特殊字符需要逐段 URL 编码，否则 urllib 用 ascii 编码会报错
        api_path = "/repos/{}/{}/contents/{}".format(
            owner, REPO,
            "/".join(urllib.parse.quote(seg, safe="") for seg in rel.split("/")),
        )

        sha = None
        st, existing, _ = req("GET", api_path)
        if st == 200:
            sha = existing.get("sha")

        payload = {"message": f"upload {rel}", "content": content}
        if sha:
            payload["sha"] = sha

        # 网络间歇性 401/超时，重试最多 3 次
        st, result = 0, {}
        for attempt in range(1, 4):
            st, result, _ = req("PUT", api_path, payload)
            if st in (200, 201):
                break
            if attempt < 3:
                time.sleep(2 * attempt)

        if st in (200, 201):
            ok += 1
            print(f"  OK   {rel}")
        else:
            print(f"  FAIL {rel}: HTTP {st} {result.get('message', '')}")

    print(f"\n完成：{ok}/{len(files)} 个文件上传成功")
    print(f"仓库地址：{repo['html_url']}")
    print(f"Actions：{repo['html_url']}/actions")
    print("\n下一步：Settings → Secrets and variables → Actions 里配置 Cookie 等凭据，然后手动触发一次验证。")


if __name__ == "__main__":
    main()
