# 自动签到（GitHub Actions + 青龙面板）

配置驱动的 AI 平台每日签到框架。账号凭据全部走环境变量 / Secrets，脚本不硬编码任何账号信息；支持幂等判定、回读核验、多渠道通知、保活心跳。

> ⚠️ **合规提示**：多数平台用户协议禁止用自动化脚本获取积分。本工具仅供个人在**自己的账号、自己的设备**上每日一次使用；批量多账号、代挂、账号交易不在支持范围。是否使用、后果自负。

---

## 覆盖平台与调度分工

| 平台 | 签到方式 | 调度 |
|---|---|---|
| 豆包（电脑端「天天领额度」） | 纯 HTTP 接口 | GitHub Actions / 青龙 |
| 智谱清言 | 纯 HTTP + 本地签名 | GitHub Actions / 青龙 |
| AnyRouter / AgentRouter 等中转站 | 接口 / 登录触发 | GitHub Actions / 青龙 |
| WorkBuddy / CodeBuddy、Trae、Qoder、MiniMax | 桌面客户端 CDP 接管 | 本机 Windows 计划任务（见 `../README-local.md`） |

> GitHub Actions / 青龙是云端环境，**无法接管桌面客户端**，客户端类平台只能走本机方案。

---

## 快速开始（GitHub Actions）

1. Fork 本仓库到你自己的 GitHub 账号。
2. 进入 `Settings → Secrets and variables → Actions → New repository secret`，添加下方列出的凭据。
3. 打开 `Actions` 页，首次会提示 **"I understand my workflows, go ahead and enable them"**，点启用。
4. 任选一个 workflow → `Run workflow` 手动触发一次验证；勾选 `dry_run` 可只检查不发请求。
5. 定时触发会自动运行；公开仓库 60 天无活动会被禁用，`keepalive.yml` 每月空提交保活。

### 需要配置的 Secrets

**豆包**（`doubao.yml`）

| Secret | 说明 |
|---|---|
| `DOUBAO_CHECKIN_URL` | 签到接口地址（F12 → Network 抓包得到） |
| `DOUBAO_COOKIE` | 登录后浏览器里的 Cookie |
| `DOUBAO_CHECKIN_BODY` / `DOUBAO_CHECKIN_HEADERS` | 请求体 / 额外请求头（JSON，可选） |
| `DOUBAO_VERIFY_URL` | 回读核验接口（可选，建议配） |

**智谱清言**（`zhipu.yml`）：`ZHIPU_CHECKIN_URL`、`ZHIPU_COOKIE`、`ZHIPU_CHECKIN_BODY`、`ZHIPU_CHECKIN_HEADERS`、`ZHIPU_VERIFY_URL`

**中转站**（`newapi.yml`）：`ACCOUNTS_JSON`（JSON 数组，见下）

```json
[
  {"name":"anyrouter-main","site":"anyrouter","cookies":"session=xxx"},
  {"name":"agentrouter-1","site":"agentrouter","cookies":"session=yyy"},
  {"name":"custom-site","site":"generic","checkin_url":"https://x/api/sign","method":"POST","cookies":"k=v"}
]
```

> `site` 取值：`anyrouter` / `agentrouter` / `generic`。AgentRouter 没有独立签到接口，脚本用「查今日记录」的保守策略，不强调已失效的 `/api/user/checkin`。
>
> **安全**：只填目标站点自己的 Cookie。切勿把 github.com / linux.do 的第三方登录 Cookie 粘到中转站——有人因此被针对性检查。

**通知（任选一个或多个，全局共用）**：`SERVERCHAN_SCKEY`、`PUSHPLUS_TOKEN`、`WECOM_WEBHOOK`、`DINGTALK_WEBHOOK`、`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`、`BARK_URL`、`CUSTOM_WEBHOOK`

---

## 青龙面板部署（Docker）

青龙面板适合多脚本、多账号统一管理，常驻 VPS /  NAS / 家用小主机。本机 Windows 未安装 Docker，以下为通用部署命令。

### 1. 安装青龙（Docker）

```bash
docker run -d \
  --name qinglong \
  -p 5700:5700 \
  -v $PWD/ql/config:/ql/config \
  -v $PWD/ql/log:/ql/log \
  -v $PWD/ql/db:/ql/db \
  -v $PWD/ql/scripts:/ql/scripts \
  -v $PWD/ql/jbot:/ql/jbot \
  --restart unless-stopped \
  whyour/qinglong:latest
```

浏览器打开 `http://服务器IP:5700`，按向导初始化（设置用户名密码、通知方式）。

### 2. 配置环境变量

青龙面板 → **环境变量** → 新建，把上面 Secrets 对应的值逐个添加，名称保持一致（如 `DOUBAO_COOKIE`、`ACCOUNTS_JSON` 等）。青龙会自动注入到脚本进程。

### 3. 导入脚本

把本仓库 `scripts/` 下的 `checkin.py`、`newapi.py`、`notify.py` 上传到青龙的 `/ql/scripts/auto-checkin/` 目录（或挂卷后直接放入宿主机对应目录）。

### 4. 添加定时任务

青龙面板 → **定时任务** → 新建：

| 名称 | 命令 | cron |
|---|---|---|
| 豆包签到 | `python3 /ql/scripts/auto-checkin/checkin.py` | `5 0 * * *` |
| 智谱签到 | `PLATFORM=智谱清言 python3 /ql/scripts/auto-checkin/checkin.py` | `0 9 * * *` |
| 中转站签到 | `python3 /ql/scripts/auto-checkin/newapi.py` | `30 9 * * *` |

> 青龙的 cron 按面板本地时区解释（默认北京时间），与 GitHub Actions 的 UTC cron 不同，注意区分。`checkin.py` 默认读 `CHECKIN_*` 前缀环境变量，智谱需要在命令里用 `ZHIPU_*` 变量——青龙复用同一脚本时，建议给智谱单独复制一份 `checkin_zhipu.py` 并把变量名改成 `ZHIPU_*`，或直接在青龙里配置 `CHECKIN_*` 统一变量。

---

## 本地自测

```bash
cp .env.example .env      # 填入自己的值
set -a; source .env; set +a
python scripts/checkin.py          # 真实签到
DRY_RUN=true python scripts/checkin.py   # 演练，不发请求
python notify.py "测试" "内容"     # 测试通知渠道
```

---

## 常见问题

- **Actions 定时任务不触发**：`schedule` 高峰期延迟 1~2 小时正常；确认已启用 workflow；公开仓库靠 `keepalive.yml` 保活。
- **Cookie 失效**：Cookie 约 1 个月有效期，过期重新抓包更新 Secret。
- **机房 IP 被 WAF 拦**：中转站（尤其 AgentRouter）会拦 GitHub Actions runner IP，需配住宅代理 `CHECKIN_PROXY`。
- **签到了但没到账**：积分有有效期（扣子 1 天、Qoder 当日、MiniMax 30 天、WorkBuddy 月底清零）；配了 `VERIFY_URL` 可回读确认。
- **不确定状态**：HTTP 5xx 不代表服务端没处理，脚本标为 UNCERTAIN 不自动重试，需人工核查。

## 目录结构

```
auto-checkin/
├── .github/workflows/   # doubao / zhipu / newapi / keepalive
├── scripts/
│   ├── checkin.py       # 通用 HTTP 签到引擎
│   ├── newapi.py        # 中转站多账号
│   └── notify.py        # 通知渠道分发
├── .env.example
├── .gitignore
└── README.md
```
