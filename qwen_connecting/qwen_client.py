#負責連線設定
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(override=True)

BASE_URL = os.getenv("QWEN_BASE_URL")
MODEL = os.getenv("QWEN_MODEL")
API_KEY = os.getenv("QWEN_API_KEY")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)