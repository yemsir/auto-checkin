# 青龙面板部署指南

青龙面板适合多脚本 / 多账号统一管理，常驻在 VPS、NAS、家用小主机上（Docker 环境）。

> 本机 Windows 未安装 Docker，无法在此直接运行青龙。以下为通用部署步骤，在任意有 Docker 的 Linux 机器上执行即可。

## 1. 安装青龙面板

```bash
mkdir -p ql && cd ql
docker run -d \
  --name qinglong \
  -p 5700:5700 \
  -v $PWD/config:/ql/config \
  -v $PWD/log:/ql/log \
  -v $PWD/db:/ql/db \
  -v $PWD/scripts:/ql/scripts \
  -v $PWD/jbot:/ql/jbot \
  --restart unless-stopped \
  whyour/qinglong:latest
```

打开 `http://服务器IP:5700`，按向导初始化（设置管理员账号密码、通知渠道）。

## 2. 导入脚本

把 `qinglong/scripts/ql_checkin.py` 和上层 `scripts/notify.py` 一起放到青龙脚本目录：

```bash
mkdir -p ql/scripts/auto-checkin
cp qinglong/scripts/ql_checkin.py ql/scripts/auto-checkin/
cp scripts/notify.py ql/scripts/auto-checkin/
```

## 3. 配置环境变量

青龙面板 → **环境变量** → 新建，逐条添加（名称与 GitHub 侧一致）：

| 变量 | 说明 |
|---|---|
| `CHECKIN_URL` | 签到接口地址（F12 抓包） |
| `CHECKIN_METHOD` | 请求方法，默认 POST |
| `CHECKIN_BODY` | 请求体 JSON（可选） |
| `CHECKIN_COOKIE` | 登录 Cookie |
| `CHECKIN_HEADERS` | 额外请求头 JSON（可选） |
| `SUCCESS_KEYWORDS` / `ALREADY_KEYWORDS` / `FAIL_KEYWORDS` | 判定关键词（可选，有默认值） |
| `PLATFORM` | 平台名，用于通知标题（如「豆包」） |
| `ACCOUNTS_JSON` | 中转站多账号 JSON 数组（跑 newapi.py 时用） |

> 通知：青龙自带通知机制，脚本会优先调用青龙内置 `notify`；也可复用 `.env.example` 里的 Server 酱 / PushPlus 等变量。

**多平台**：青龙环境变量是按全局注入的，不同平台要各配一套 `CHECKIN_*`。推荐做法：

- 方案 A（简单）：给每个平台复制一份 `ql_checkin.py`，文件名区分（如 `ql_doubao.py` / `ql_zhipu.py`），在青龙里为不同脚本用「环境变量分组」——但青龙原生不支持按脚本分组变量，所以更实用的是方案 B。
- 方案 B（推荐）：豆包、智谱各自用独立的**订阅 + 独立环境变量前缀**。把脚本里的 `CHECKIN_*` 改成对应平台前缀（如 `DOUBAO_*`），青龙里配 `DOUBAO_COOKIE` 等；这就是上层 `scripts/checkin.py` 的行为——青龙同样可以直接跑它，只要把变量名改成平台前缀即可。

## 4. 添加定时任务

青龙面板 → **定时任务** → 新建：

| 名称 | 命令 | cron（北京时间） |
|---|---|---|
| 豆包签到 | `python3 /ql/scripts/auto-checkin/ql_checkin.py` | `5 0 * * *` |
| 智谱签到 | `python3 /ql/scripts/auto-checkin/ql_checkin.py`（配另一套变量） | `0 9 * * *` |
| 中转站签到 | `python3 /ql/scripts/auto-checkin/newapi.py` | `30 9 * * *` |

> 青龙 cron 按面板时区解释（默认北京时间），与 GitHub Actions 的 UTC cron 不同。

## 5. 与 GitHub Actions 的分工建议

两套调度**不要对同一平台重复运行**（会触发幂等逻辑，虽不重复领但增加请求和风控风险）。推荐：

- **GitHub Actions**：跑纯 HTTP 类平台，零成本、无需常开机器 —— 作为主力。
- **青龙面板**：作为兜底 / 备份，只在 Actions 失败或 Cookie 临时失效时手动补跑；或用来管理不方便放 GitHub Secrets 的敏感账号。
- **本机计划任务**：只跑需要 CDP 接管客户端的平台（WorkBuddy / Trae / Qoder / MiniMax）。

这样三套调度互补，且任一平台每天最多一次有效签到。
