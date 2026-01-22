# aiapp/utils/ai_json.py

import json
import re

def extract_json_from_ai(text: str) -> dict:
    """
    Extracts first valid JSON object from AI output.
    Works even if AI adds explanations before/after JSON.
    """
    if not text:
        raise ValueError("Empty AI response")

    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("No JSON object found in AI response")

    json_str = match.group(0)
    return json.loads(json_str)
