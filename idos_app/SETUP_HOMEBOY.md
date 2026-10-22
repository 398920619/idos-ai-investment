# HomeBoy 分支安装与运行

适用：Windows、新电脑首次运行。当前源码版本为 `20261021-visual-research-5`。

## 1. 获取代码

在 GitHub 选择 **HomeBoy** 分支下载 ZIP 并完整解压，或者：

```powershell
git clone --branch HomeBoy --single-branch https://github.com/398920619/idos-ai-investment.git
cd idos-ai-investment
```

私有仓库需要用有访问权限的 GitHub 账号登录。不要直接双击 HTML 文件。

## 2. 安装 Python 环境

安装 Python 3.11（64 位），勾选添加到 PATH。打开仓库根目录的 PowerShell：

```powershell
python -m venv idos_app/upgrade/.venv
./idos_app/upgrade/.venv/Scripts/python.exe -m pip install --upgrade pip
./idos_app/upgrade/.venv/Scripts/python.exe -m pip install -r idos_app/backend/requirements.txt -r idos_app/upgrade/requirements.txt requests beautifulsoup4
```

如果 `python` 跳转微软商店，请先完成 Python 安装，重新打开终端。安装依赖需要网络；安装失败时保留具体错误信息排查，不要上传整个 `.venv`。

## 3. 配置与启动

本次按项目所有者要求保留 `idos_app/backend/.env` 中的现有配置；不要用 `.env.example` 覆盖它。`DEEPSEEK_API_KEY` 用于项目已配置的 DeepSeek 接口，调用仍会使用该账户余额。配置未随其他方式分发时，可自行从 `.env.example` 复制并填写。

双击 `idos_app/start_idos.cmd`，等待健康检查完成后打开：

- 公司分析与统一 IDOS 报告：`http://127.0.0.1:8011/analysis`
- 研究工作台：`http://127.0.0.1:8011/`
- 统一经济观测与预测：`http://127.0.0.1:8011/economy`
- 政策分析：`http://127.0.0.1:8011/policy`
- 研究流程与升级建议：`http://127.0.0.1:8011/studio`

停止服务：双击 `idos_app/stop_idos.cmd`。重复启动会复用健康服务；进程异常退出后有限次自动恢复，持续崩溃会停止重试。电脑关机后不会继续运行，重新开机需再次启动。默认仅监听本机地址。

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
