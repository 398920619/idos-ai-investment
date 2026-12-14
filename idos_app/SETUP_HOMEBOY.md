# HomeBoy 分支安装与运行

适用：Windows、macOS 和 Linux。当前源码版本为 `20261021-visual-research-5`。

## 1. 获取代码

在 GitHub 选择 **HomeBoy** 分支下载 ZIP 并完整解压，或者：

```powershell
git clone --branch HomeBoy --single-branch https://github.com/398920619/idos-ai-investment.git
cd idos-ai-investment
```

私有仓库需要用有访问权限的 GitHub 账号登录。不要直接双击 HTML 文件。

## 2. 安装 Python 环境

安装 Python 3.11 或更新版本。Windows 勾选添加到 PATH，在仓库根目录打开 PowerShell：

```powershell
python -m venv idos_app/upgrade/.venv
./idos_app/upgrade/.venv/Scripts/python.exe -m pip install --upgrade pip
./idos_app/upgrade/.venv/Scripts/python.exe -m pip install -r idos_app/backend/requirements.txt -r idos_app/upgrade/requirements.txt requests beautifulsoup4
```

如果 `python` 跳转微软商店，请先完成 Python 安装，重新打开终端。安装依赖需要网络；安装失败时保留具体错误信息排查，不要上传整个 `.venv`。

macOS / Linux 在仓库根目录打开终端：

```bash
python3 -m venv idos_app/upgrade/.venv
idos_app/upgrade/.venv/bin/python -m pip install --upgrade pip
idos_app/upgrade/.venv/bin/python -m pip install -r idos_app/backend/requirements.txt -r idos_app/upgrade/requirements.txt requests beautifulsoup4
```

## 3. 配置与启动

本次按项目所有者要求保留 `idos_app/backend/.env` 中的现有配置；不要用 `.env.example` 覆盖它。`DEEPSEEK_API_KEY` 用于项目已配置的 DeepSeek 接口，调用仍会使用该账户余额。配置未随其他方式分发时，可自行从 `.env.example` 复制并填写。

Windows 双击 `idos_app/start_idos.cmd`；macOS 双击 `idos_app/start_idos.command`（成功后自动打开浏览器）。终端也可在仓库根目录运行：

```bash
idos_app/upgrade/.venv/bin/python idos_app/start_background.py --open
```

启动器优先使用 8011；被其他程序占用时，在 8012–8020 中选择可用端口，输出实际访问地址。重复启动会复用当前服务。**请使用启动窗口显示的地址**，不要继续访问被其他程序占用的旧端口。

默认端口可用时，各页面地址为：

- 公司分析与统一 IDOS 报告：`http://127.0.0.1:8011/analysis`
- 研究工作台：`http://127.0.0.1:8011/`
- 统一经济观测与预测：`http://127.0.0.1:8011/economy`
- 政策分析：`http://127.0.0.1:8011/policy`
- 研究流程与升级建议：`http://127.0.0.1:8011/studio`

停止服务：Windows 双击 `idos_app/stop_idos.cmd`；macOS 双击 `idos_app/stop_idos.command`，或使用同一 Python 运行 `idos_app/service_supervisor.py --stop`。进程异常退出后有限次自动恢复，持续崩溃会停止重试。电脑关机后不会继续运行。默认仅监听本机地址。

Windows 可选择在当前用户登录后启动。在项目根目录运行 `./idos_app/login_startup.ps1 -Action Enable` 创建启动快捷方式，用 `-Action Status` 查看，用 `-Action Disable` 删除本项目的登录快捷方式。停止当前服务和取消下次登录启动是两个独立操作。登录不会自动调用聊天模型或打开浏览器。已登录的用户可以在“问题诊断”查看上次服务检查的时间。

固定端口可传 `--port 8012`，或设置环境变量 `IDOS_PORT=8012`；指定端口被占用时会明确报错，不会关闭其他应用。前台调试使用 `python3 idos_app/run_idos.py --port 8012`（使用已安装依赖的 Python），停止时按 Ctrl+C。启动日志保存在 `idos_app/upgrade/cache/service-logs/`。

遇到 502 时先核对启动窗口是否提示成功以及实际端口。若日志显示正常且直接访问本机成功，但浏览器仍返回 502，请在代理工具中让 `127.0.0.1` 和 `localhost` 绕过代理。

## 4. 新电脑的数据范围

代码包含分析模型、取数逻辑、页面、图表、测试和启动程序。虚拟环境、数据库、聊天、冻结报告、研究档案、已抓取财报与历史缓存没有随代码上传；首次使用需要在界面重新获取或生成。报告链接中的旧版本编号在新电脑上不会自动存在。公开数据源可能限流或暂时失效，缺失项仍需按页面提示核验。

图表使用仓库内资源，不依赖外部图表 CDN。财报和新闻获取需要网络；AI 分析需要配置的模型接口可用且有余额。升级建议不等于已经自动修改正式模型，仍须按候选版本和用户验收流程处理。

## 5. 可选的离线回归检查

```powershell
./idos_app/upgrade/.venv/Scripts/python.exe -m pip install httpx
./idos_app/upgrade/.venv/Scripts/python.exe -m unittest discover -s idos_app/backend/tests -v
Push-Location idos_app
./upgrade/.venv/Scripts/python.exe -m unittest discover -s upgrade -p 'test_*.py' -v
Pop-Location
```

前端回归需要另外安装 Node.js：

```powershell
node --test idos_app/static/tests/*.test.cjs
```

自动测试使用样例或模拟接口，不代表所有实时行情、新闻来源和付费模型接口此刻均可用。
