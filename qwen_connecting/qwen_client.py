#負責連線設定
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

# 明確載入與本檔同資料夾的 .env，不受執行時所在目錄影響
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, override=True)

BASE_URL = os.getenv("QWEN_BASE_URL")
MODEL = os.getenv("QWEN_MODEL")
API_KEY = os.getenv("QWEN_API_KEY")

_missing = [n for n, v in [("QWEN_API_KEY", API_KEY), ("QWEN_BASE_URL", BASE_URL), ("QWEN_MODEL", MODEL)] if not v]
if _missing:
    raise RuntimeError(
        f"Missing {', '.join(_missing)}. Copy {ENV_PATH.with_name('.env.example')} to {ENV_PATH} and fill in the values."
    )

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
