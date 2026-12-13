# 本机客户端平台方案（WorkBuddy / Trae / Qoder / MiniMax）

这些平台的签到入口在**桌面客户端内部**，GitHub Actions 和青龙面板（云端）无法接管，只能用本机方案。

## 推荐工具：zaoba（早八）

开源项目 `XeroChina/zaoba`，Playwright + CDP 接管客户端，覆盖 WorkBuddy / 豆包工作 / 智谱清言 / MiniMax Code / Trae CN / Qoder CN，带本地 Web 控制台、dry-run 演练、日报、随机延迟、补跑。

### Windows 安装步骤

```powershell
# 1. 克隆（GitHub 不通就用镜像）
git clone https://gh-proxy.com/https://github.com/XeroChina/zaoba.git $env:USERPROFILE\Desktop\zaoba
cd $env:USERPROFILE\Desktop\zaoba

# 2. 自检
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1 -Check

# 3. 安装（复用系统 Edge，省 570MB）
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1

# 4. 演练（只检查不签到）
npm run dry-run

# 5. 真跑一次
npm run checkin

# 6. 装定时任务（任务计划程序，每天 08:00 + 12:30 补跑）
powershell -ExecutionPolicy Bypass -File scripts\install-service.ps1

# 7. 打开控制台 http://127.0.0.1:7788
npm run web
```

前置：Windows 10/11、Node ≥ 18（本机已装 v22）。

### 关键约束

- **电脑不能睡眠**：锁屏/熄屏会跑，但合盖睡眠、关机不会跑。Windows 安装脚本已勾选「唤醒计算机运行此任务」。
- **首次要登录一次**：WorkBuddy 用客户端扫码；智谱清言跑 `npm run login`。登录态存在 `%USERPROFILE%\.zaoba\profile`，升级不丢。
- **客户端要装且登录**：Trae / Qoder / MiniMax 需先装好客户端并登录，zaoba 才能接管。
- **默认只启用部分平台**：用 `npm run list` 查看，`npm run enable -- trae-cn` 启用指定平台。
- **排障**：`npm run probe` 扫描页面按钮文案（平台改版后校准关键词用）。

### 与本机的配合

zaoba 跑在 Windows 本机，与 GitHub Actions / 青龙互不冲突。三套调度覆盖全部平台：

| 调度 | 平台 | 环境 |
|---|---|---|
| GitHub Actions | 豆包、智谱清言、中转站 | 云端 |
| 青龙面板 | 豆包、智谱清言、中转站（兜底/备份） | Docker 服务器 |
| 本机 zaoba + 计划任务 | WorkBuddy、Trae、Qoder、MiniMax、豆包工作 | Windows 本机 |

> 同一平台不要在多套调度里重复开跑。

**注意**：以上安装步骤会下载约 1.5GB 依赖、创建 Windows 计划任务、需要扫码登录，属于对系统的实质修改，因此未自动执行——需要你确认后我再代装，或你自己按上面步骤操作。
