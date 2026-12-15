import os
import json
import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import requests
from dotenv import load_dotenv

from backend.services.model_routing import model_for
from utils import create_cgu_client

load_dotenv()

CGU_API_KEY = os.getenv("CGU_API_KEY")
CGU_BASE_URL = os.getenv("CGU_BASE_URL", "https://air.cgu.edu.tw/mercuryapi/v1")
CGU_MODEL = model_for("summary")  # chosen in Settings > Connection > AI models
CGU_VERIFY_SSL = os.getenv("CGU_VERIFY_SSL", "true").lower() != "false"

if not CGU_API_KEY:
    raise ValueError("Missing CGU_API_KEY. Please set it in your .env file.")

headers = {
    "Authorization": f"Bearer {CGU_API_KEY}",
    "Content-Type": "application/json",
}

print("=== 1. Checking CGU usage/quota ===")
usage_url = f"{CGU_BASE_URL}/me/usage"
usage_res = requests.get(
    usage_url,
    headers={"Authorization": f"Bearer {CGU_API_KEY}"},
    timeout=30,
    verify=CGU_VERIFY_SSL,
)

print("Status:", usage_res.status_code)
if usage_res.ok:
    usage_data = usage_res.json()
    print(json.dumps(usage_data, indent=2, ensure_ascii=False)[:2000])
else:
    print(usage_res.text)
    raise SystemExit("Usage check failed.")

print("\n=== 2. Checking available models ===")
models_url = f"{CGU_BASE_URL}/models"
models_res = requests.get(
    models_url,
    headers={"Authorization": f"Bearer {CGU_API_KEY}"},
    timeout=30,
    verify=CGU_VERIFY_SSL,
)

print("Status:", models_res.status_code)
if models_res.ok:
    models_data = models_res.json()
    model_ids = [m.get("id") for m in models_data.get("data", []) if m.get("id")]

    print(f"Found {len(model_ids)} models.")
    print("First 20 models:")
    for model_id in model_ids[:20]:
        print("-", model_id)

    if CGU_MODEL not in model_ids:
        print(f"\nWARNING: Your selected model '{CGU_MODEL}' was not found in the first model list.")
        print("If the response test fails, pick an available model in Settings > Connection > AI models.")
else:
    print(models_res.text)
    raise SystemExit("Model list check failed.")

print("\n=== 3. Testing Responses API ===")
client = create_cgu_client(CGU_API_KEY, CGU_BASE_URL)

try:
    response = client.responses.create(
        model=CGU_MODEL,
        input=(
            "You are CGU Mail Copilot. "
            "Reply in one short sentence: API test successful."
        ),
        max_output_tokens=80,
    )

    print("Response:")
    print(response.output_text)

except Exception as e:
    print("\nResponses API test failed.")
    print("Error:")
    print(e)
    print("\nPossible fixes:")
    print("1. Check that the summary model (Settings > Connection > AI models) is in your model list.")
    print("2. Try another smaller model from the printed list.")
    print("3. Check whether your quota is exhausted.")