# yourapp/gemini_client.py
import os
import json

# If you want to enable a real HTTP call, uncomment `import requests` and the code in `call_gemini`.
# import requests

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')


def call_gemini(prompt: str, max_tokens: int = 1200) -> dict:
    """
    Placeholder wrapper for calling Gemini (or other LLM).
    Currently returns a stable sample structure for local dev.

    To use a real HTTP API, uncomment the requests example below and adapt it
    to your provider's endpoint and auth method.
    """
    # ---------- Example live-call (pseudo; adapt to provider) ----------
    # url = "https://api.example.com/v1/generate"
    # headers = {
    #     "Authorization": f"Bearer {GEMINI_API_KEY}",
    #     "Content-Type": "application/json",
    # }
    # payload = {
    #     "prompt": prompt,
    #     "max_tokens": max_tokens,
    #     # other provider-specific params...
    # }
    # resp = requests.post(url, headers=headers, json=payload, timeout=30)
    # resp.raise_for_status()
    # # parse according to the provider's response shape
    # text = resp.json().get("text") or resp.text
    # # If provider returns raw text that contains JSON, parse it:
    # try:
    #     return json.loads(text)
    # except Exception:
    #     # fallback: return provider json
    #     return resp.json()
    # ------------------------------------------------------------------

    # Stable sample used during development so you don't depend on API during testing:
    sample = {
        "technical": [
            {
                "q": "Explain how you would optimize a SQL query.",
                "difficulty": "mid",
                "time_sec": 120
            }
        ],
        "behavioral": [
            {
                "q": "Tell me about a time you handled conflict."
            }
        ],
        "hr": [
            {
                "q": "Why do you want to work here?"
            }
        ],
        "coding": [
            {
                "q": "Reverse a linked list.",
                "language": "python",
                "time_min": 30,
                "task": "Reverse a singly linked list",
                "testcases": [
                    {"input": "1->2->3", "output": "3->2->1"},
                    {"input": "1", "output": "1"}
                ]
            }
        ],
        "weakness": [
            {
                "q": "What is an area for improvement you're actively working on?",
                "note": "Suggested because resume shows brief experience in X"
            }
        ]
    }

    return sample
