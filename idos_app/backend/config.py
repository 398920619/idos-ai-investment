"""IDOS 投资决策助手 - 配置模块"""
import os
from dotenv import load_dotenv

load_dotenv()

# ---------- DeepSeek / AI 配置 ----------
# DeepSeek 兼容 OpenAI 协议；免费档可用 deepseek-chat / deepseek-v4-flash
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# 备选 OpenAI 兼容模型（DeepSeek 失败/余额不足/超时后自动 fallback）
ALT_MODEL_URL = os.getenv("ALT_MODEL_URL", "")
ALT_MODEL_KEY = os.getenv("ALT_MODEL_KEY", "")
ALT_MODEL_NAME = os.getenv("ALT_MODEL_NAME", "gpt-4o-mini")

# ---------- 服务配置 ----------
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
JWT_SECRET = os.getenv("JWT_SECRET", "idos-dev-secret-change-me")
JWT_ALGO = "HS256"
TOKEN_EXPIRE_HOURS = int(os.getenv("TOKEN_EXPIRE_HOURS", "72"))

# ---------- 数据库 ----------
DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "idos.db"))

# ---------- 数据模式 ----------
# auto = 先 AKShare 实时，失败回退离线样例；live = 强制实时；sample = 仅离线样例
DATA_MODE = os.getenv("DATA_MODE", "auto")

# ---------- 估值默认参数（可被前端/按行业覆盖）----------
DEFAULT_PARAMS = {
    "dcf": {
        "stage1_years": 5,
        "base_growth_mean": 0.12,
        "base_growth_std": 0.05,
        "wacc_mean": 0.09,
        "wacc_std": 0.015,
        "terminal_growth_low": 0.005,
        "terminal_growth_high": 0.03,
        "fcf_factor_std": 0.10,
        "mc_runs": 10000,
        "seed": 42,
        "t_df": 5,                 # Student-t 自由度（肥尾）
        "tail_shock_prob": 0.05,   # 极端崩溃情景注入概率
    },
    "ddm": {
        "stage1_years": 5,
        "base_growth_mean": 0.08,
        "base_growth_std": 0.04,
        "cost_equity_mean": 0.085,
        "cost_equity_std": 0.015,
        "terminal_growth_low": 0.01,
        "terminal_growth_high": 0.035,
        "t_df": 5,
        "tail_shock_prob": 0.05,
        "mc_runs": 10000,
        "seed": 42,
    },
}
