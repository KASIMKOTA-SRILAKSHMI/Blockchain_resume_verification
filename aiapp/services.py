import requests
import json
from django.conf import settings

def call_gemini(system_prompt: str, user_payload: dict):
    """
    Generic Gemini wrapper returning parsed JSON.
    """
    url = f"{settings.GEMINI_URL}?key={settings.GEMINI_API_KEY}"

    body = {
        "contents": [
            {"role": "user",
             "parts": [{"text": system_prompt + "\n" + json.dumps(user_payload)}]
             }
        ]
    }

    resp = requests.post(url, json=body, timeout=80)
    resp.raise_for_status()

    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]

    # Try parse JSON strictly
    try:
        return json.loads(text)
    except:
        # fallback
        return {"raw": text}
