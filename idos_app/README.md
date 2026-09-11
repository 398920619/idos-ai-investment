# IDOS 投资决策助手（Web 版）

一个**防御型基本面分析 + 蒙特卡洛估值 + 多角 AI 辩论**的网页工具。参考你的 IDOS 2.0 文档与 invest-like.com 的「Boardroom Debate」交互设计。

## 核心能力
1. **免费实时数据接入**：
   - **现价/行情**：腾讯行情 `qt.gtimg.cn`（免费、实时、最稳）。
   - **A股财务**：AKShare 新浪年报（利润表/现金流量表/资产负债表），**精确到最新 12-31 年报（如 2025 年报）**。
   - **港股财务**：AKShare `stock_hk_financial_indicator_em`（TTM 快照）+ 分红。
   - 无网络时自动回退离线样例，保证可演示。
2. **估值模型自动选型**：按股票特征自动判断用 **DCF / DDM / 双模型并行 / 两者都不适用**（银行保险等金融机构自动判为 NONE 并提示改用 PB-ROE / EV 框架）。
3. **蒙特卡洛估值（1 万次，含肥尾）**：核心变量正态采样 + Student-t 中等肥尾 + 极端崩溃情景注入，输出乐观(P90)/中性(P50)/悲观(P10)/肥尾极端(P5) 价值区间与安全边际、胜率。
4. **IDOS 五步分析报告**：战略筛选漏斗 → 深度解剖 → 估值与肥尾压测 → 终极审判 → 跟踪复盘（防御优先、强制看空报告）。
5. **预先失败推理 · 5 角分饰**：乐观派 / 做空派(芒格清单) / 红队攻击手 / 风险合规官 / 终审法官(含「若 12 个月后失败，为何？」预先失败推演)。当前由 **1 个 DeepSeek 分饰 5 角**；后续有钱可接 5 个独立 AI。
6. **文件上传窗口**：可上传财报/笔记（txt/csv/md/json/docx），作为 AI 分析的补充上下文。
7. **账户系统**：注册 / 登录（JWT + SQLite，密码加盐哈希）。
8. **扫码支付入口**：支付二维码（占位，接入微信支付商户号即上线收款），含 Free/Pro/终身 三档。

## 技术栈
- 后端：FastAPI + AKShare + NumPy + DeepSeek(OpenAI 兼容) + PyJWT + Segno(二维码)
- 前端：原生 HTML/CSS/JS，图表与 Markdown 自渲染（**无外部 CDN，离线可用**）
- 铁律：**所有估值数值由代码计算，AI 仅做解读**，杜绝大模型幻觉导致估值错误。

## 运行
```bash
cd idos_app/backend
pip install -r requirements.txt          # 或已装入隔离 venv
cp .env.example .env                     # 填 DEEPSEEK_API_KEY（可留空走本地模板）
# DATA_MODE 默认 auto（先实时 AKShare/腾讯，失败回退样例）；可改 live / sample
python main.py                           # 默认 http://127.0.0.1:8000
```
浏览器打开 `http://127.0.0.1:8000`。

## 数据时效说明（重要）
- 当前系统时间 2026-08，**2025 年报（2026-04 发布）已可正常拉取**；**2026 年报在现实里要到 2027 年才发布**，因此"最新年报"指 2025 年报 + 2026 中报（如有）。
- 现价来自腾讯行情（盘中/盘后实时），财报来自 AKShare 新浪/东财年度报表。
- 若某股票实时接口偶发失败，会自动回退离线样例并显示 `data_source=sample`。

## 配置（.env）
| 变量 | 说明 |
|---|---|
| `DEEPSEEK_API_KEY` | DeepSeek Key。**注意：需账户有余额**（免费档耗尽会返回 402）。无 Key 或余额不足时，AI 报告/5角自动回退本地数据驱动模板，功能照常 |
| `DEEPSEEK_MODEL` | `deepseek-chat` / `deepseek-v4-flash` / `deepseek-reasoner` |
| `DATA_MODE` | `auto`(先实时后回退) / `live`(强制实时) / `sample`(仅样例) |
| `JWT_SECRET` | 改掉默认密钥 |

## 目录
```
idos_app/
  backend/  main.py config.py data_provider.py valuation.py
            ai_client.py prefailure.py auth.py payment.py
            sample_data.py requirements.txt .env.example
  static/   index.html styles.css app.js
```

## 估值引擎关键参数（config.py，可按行业覆盖）
- 蒙特卡洛 10000 次，固定随机种子 42，可复现
- **可持续增速由基本面推导**：`g = ROE × (1 − 派息率)`，上限 20%（不再用固定 12%/8%）。这样估值真正跟随公司质量。
- DCF：两阶段，WACC N(9%,1.5%)、永续增长 U(0.5%,3%)
- DDM：两阶段，要求回报 N(8.5%,1.5%)
- 肥尾：Student-t(df=5) 中等肥尾 + 5% 概率极端崩溃冲击（增长转负、WACC 飙升）

## 免责声明
本工具仅为个人研究辅助，所有估值由模型推算、AI 仅做解读，**不构成任何投资建议或买卖指令**。投资有风险，决策须自主，并遵守所在地区法律法规。金融机构等不适用 DCF/DDM 的标的，请改用专用框架。

## 回归验证

安装开发测试依赖后，在仓库根目录运行：
```bash
pip install httpx
python -m unittest discover -s idos_app/backend/tests -v
```
测试使用样例数据和模拟接口，不请求实时行情或付费模型。

当前实现说明：
- `live` 模式行情失败时直接报错；`auto` 模式可回退样例。
- 上传材料作为未核验参考文本传给 AI 报告，最多使用前 2000 字；本地模板不分析附件内容。
- 重算参数限制模拟次数为 100–100000、预测年数为 1–50；双模型采用用户明确指定的模拟次数以对齐样本；同时指定两个不同次数时返回参数错误。
- 主分析接口由 FastAPI 在线程池中执行；重算的数据获取及估值也转入线程池。
- 当前估值实际使用正态采样加极端冲击；Student-t 函数尚未接入，前文关于 Student-t 的描述不代表已实现。
