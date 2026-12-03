#測試連線
from qwen_client import client, MODEL, BASE_URL, API_KEY

print("Base URL:", BASE_URL)
print("Model:", repr(MODEL))
print("Key:", (API_KEY[:4] + "..." + API_KEY[-4:]) if API_KEY else "None")

resp = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": "請回覆：連線成功"}],
)
print("Qwen 回覆:", resp.choices[0].message.content)