# 豆包自动签到 · 快速上手

目标：让 GitHub Actions 每天自动领豆包「天天领额度」的活动额度。全程约 15 分钟，唯一需要你动手的是**抓包**——因为签到接口和 Cookie 是你的账号专属信息，任何人（包括 AI）都无法代你获取。

---

## 第 0 步：理解原理（30 秒）

豆包电脑端有个"天天领额度"活动，本质是浏览器向服务器发一个 HTTP 请求。我们要做的就是把**你登录状态下发出的那一次请求**原样记录下来，交给 GitHub Actions 每天替你发一次。

需要抓两样东西：
- **签到接口地址**（`CHECKIN_URL`）
- **你的登录 Cookie**（`CHECKIN_COOKIE`）

---

## 第 1 步：抓包（关键步骤）

### 1.1 用浏览器登录豆包

打开 Chrome / Edge，访问豆包网页版并登录你的账号：
- 国内版：`https://www.doubao.com`

### 1.2 打开开发者工具

按 **F12** → 切换到 **Network（网络）** 标签 → 勾选 **Preserve log（保留日志）**。

### 1.3 触发签到

在页面上找到并点击「天天领额度」/「签到」按钮（通常在头像菜单或福利入口里）。

### 1.4 找到签到请求

在 Network 列表里找一个请求，特征：
- 名字里可能带 `checkin` / `sign` / `daily` / `task` / `award` 之类字样
- 点击后 **Preview / Response** 里能看到"签到成功"或积分/额度相关的 JSON

> 找不到？在 Network 的过滤框里输入 `sign` 或 `check` 筛选；把请求按 Size 或 Name 排序逐个看 Response。

### 1.5 复制请求信息

右键该请求 → **Copy** → 分别复制：

1. **Copy link address** → 这就是 `CHECKIN_URL`
2. **Copy as cURL (bash)** → 粘到记事本，从中提取：
   - `-H 'Cookie: ...'` 后面的一整串 → `CHECKIN_COOKIE`
   - 如果是 POST 且有请求体，`--data-raw '...'` 里的内容 → `CHECKIN_BODY`
   - 其他必要的 `-H` 头（如 `content-type`、`x-*` 签名头）→ 拼成 JSON 放 `CHECKIN_HEADERS`

**`CHECKIN_HEADERS` 示例**（把 cURL 里的头转成 JSON）：
```json
{"content-type":"application/json","x-sign":"abc123..."}
```

> 如果请求带有时间戳签名（x-sign 之类），这类接口难以直接复刻——说明这个平台不适合纯 HTTP 方案，改走本机 zaoba（见 README-local.md）。

---

## 第 2 步：推送到 GitHub

当前项目已在本机初始化好 git，但本机连不上 github.com。你在有网络（或代理）的终端里执行：

```bash
cd C:\Users\Administrator\WorkBuddy\2026-12-13-11-39-09\auto-checkin

# 1. 在 GitHub 网页上先创建一个空仓库（建议私有），拿到地址
# 2. 添加远程并推送
git remote add origin https://github.com/你的用户名/auto-checkin.git
git branch -M main
git push -u origin main
```

> 如果 push 要登录：用 GitHub Personal Access Token（Settings → Developer settings → Tokens）当密码，或用 GitHub Desktop 图形界面登录。

---

## 第 3 步：配置 Secrets

进入你的仓库 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**，添加：

| Secret 名称 | 值 | 必填 |
|---|---|---|
| `DOUBAO_CHECKIN_URL` | 第 1.5 步复制的接口地址 | ✅ |
| `DOUBAO_COOKIE` | 第 1.5 步提取的 Cookie | ✅ |
| `DOUBAO_CHECKIN_METHOD` | `POST` 或 `GET`（按抓到的请求） | 可选 |
| `DOUBAO_CHECKIN_BODY` | 请求体 JSON | 可选 |
| `DOUBAO_CHECKIN_HEADERS` | 额外请求头 JSON | 可选 |
| `SERVERCHAN_SCKEY` 或 `PUSHPLUS_TOKEN` | 通知渠道（见下） | 可选但推荐 |

> Cookie 等同于登录密码，只会存在你自己仓库的 Secrets 里，日志全程脱敏。**不要**把填好的 `.env` 提交到仓库。

---

## 第 4 步：启用并验证

1. 打开仓库的 **Actions** 标签 → 点绿色的 **"I understand my workflows, go ahead and enable them"**。
2. 左侧选 **「豆包每日签到」** → 右侧 **Run workflow** → 展开后勾选 **dry_run** → 绿色按钮运行。
3. 看运行日志：应显示 `DRY-RUN 模式：仅打印配置`、`URL=...`、`COOKIE=已配置(...)`——说明配置注入成功。
4. 再跑一次**不勾选 dry_run** 的，看结果：
   - `SUCCESS` / `ALREADY` → 成功（ALREADY 表示今天已签，幂等正常）
   - `FAIL` +「未登录/登录过期」→ Cookie 失效，重新抓
   - `UNCERTAIN` → 接口返回无法识别，把日志里的响应片段发给我，我帮你调整判定关键词

工作流默认北京时间每天 **00:05 主跑 + 00:35 兜底**。

---

## 第 5 步：配置通知（可选）

脚本支持多个渠道，配任意一个即可收到签到结果：

- **Server 酱**：访问 `sct.ftqq.com` 微信扫码登录，复制 SendKey → 填 `SERVERCHAN_SCKEY`
- **PushPlus**：访问 `pushplus.plus` 微信登录，复制 token → 填 `PUSHPLUS_TOKEN`
- **企业微信 / 钉钉机器人**：群里添加机器人，复制 Webhook URL → 填 `WECOM_WEBHOOK` / `DINGTALK_WEBHOOK`
- **Bark（iOS）**：填 `BARK_URL`

---

## 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| Actions 里找不到 workflow | 首次需手动启用；或文件没推送成功 |
| 提示「未配置 CHECKIN_URL」 | Secret 名称拼错，或没建在**仓库** Secrets 里 |
| 签到成功但没到账 | 额度有有效期，或活动没投放；看豆包活动页 |
| Cookie 用几天就失效 | 正常，Cookie 约 1 个月有效期，重新抓一次更新 Secret |
| 定时任务不触发 | 高峰期延迟 1~2 小时正常；公开仓库 60 天无活动会被禁用，项目里已有保活工作流 |
| 自定义接口判定不准 | 把响应片段发我，调整 `SUCCESS_KEYWORDS` |

---

## 卡住了怎么办

把这三样发给我，我帮你诊断：
1. 抓到的请求 cURL（**先把 Cookie 里的敏感值打码**）
2. Response 的内容
3. Actions 运行日志的截图或文本
