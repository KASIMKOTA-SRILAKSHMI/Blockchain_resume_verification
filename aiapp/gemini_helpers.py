import google.generativeai as genai


def call_gemini_generate(prompt, api_key, model_name="gemini-1.5-flash"):
    """
    SDK-based Gemini call.
    Uses ONLY model name + API key.
    No URLs. No HTTP. No JSON parsing.
    """

    if not api_key:
        raise RuntimeError("Gemini API key missing")

    # Configure SDK
    genai.configure(api_key=api_key)

    # Create model
    model = genai.GenerativeModel(model_name)

    # Generate response
    response = model.generate_content(prompt)

    # Defensive extraction
    if not response or not getattr(response, "text", None):
        raise RuntimeError("Gemini returned empty response")

    return response.text
