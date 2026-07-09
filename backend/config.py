import os
from pathlib import Path

from dotenv import load_dotenv

_ENV_PATH = Path(__file__).parent / ".env"
# .env 为项目配置源；override=True 避免 shell 中残留的 MOCK_MODE 等变量覆盖 .env
load_dotenv(_ENV_PATH, override=True)

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen-plus")
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() in ("1", "true", "yes")
JOB_SEARCH_MAX_RESULTS = int(os.getenv("JOB_SEARCH_MAX_RESULTS", "15"))
JOB_SEARCH_TIMEOUT = float(os.getenv("JOB_SEARCH_TIMEOUT", "12"))
JOB_RECOMMEND_TIMEOUT = float(os.getenv("JOB_RECOMMEND_TIMEOUT", "90"))
