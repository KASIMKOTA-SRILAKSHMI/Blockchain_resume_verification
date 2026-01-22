from django.conf import settings
from aiapp.gemini_helpers import call_gemini_generate
import logging

logger = logging.getLogger(__name__)


# def generate_verification_questions(change_summary):
#     """
#     Generates neutral, legally safe confirmation questions
#     for resume fields requiring verification.

#     Philosophy:
#     - Blockchain detects mismatch, not responsibility
#     - Candidate is asked to CONFIRM facts, not explain changes
#     - No accusatory or assumption-based language
#     """

#     # Extract only field names
#     risky_fields = (
#         list(change_summary.get("added", {}).keys()) +
#         list(change_summary.get("modified", {}).keys())
#     )

#     if not risky_fields:
#         return []

#     prompt = f"""
# You are assisting employers with resume verification.

# IMPORTANT RULES:
# - Use neutral, professional HR language
# - Do NOT imply the candidate made changes
# - Do NOT ask "why" or "what was changed"
# - Ask for confirmation of information only
# - Assume changes may be system-related

# TASK:
# Generate 2–3 short confirmation questions.
# One question per line.
# No bullets, no numbering, no explanations.

# Fields requiring confirmation:
# {", ".join(risky_fields)}
# """

#     try:
#         text = call_gemini_generate(
#             prompt,
#             api_key=settings.GEMINI_API_KEY,
#             model_name=settings.GEMINI_MODEL
#         )

#         questions = []
#         for line in text.splitlines():
#             line = line.strip()
#             if not line:
#                 continue

#             # Defensive cleanup
#             line = line.lstrip("-•0123456789. ").strip()

#             if len(line) > 10:
#                 questions.append(line)

#         return questions[:3]

#     except Exception as e:
#         logger.warning("AI questions skipped: %s", e)

#         # 🔒 SAFE FALLBACK (NO AI, STILL PROFESSIONAL)
#         return [
#             f"For verification purposes, could you please confirm your {field} details?"
#             for field in risky_fields[:2]
#         ]
from django.conf import settings
from aiapp.gemini_helpers import call_gemini_generate
from aiapp.utils.key import get_effective_gemini_key
import logging

logger = logging.getLogger(__name__)


def generate_verification_questions(change_summary, *, employer_id: int | None = None):
    """
    Generates neutral, legally safe confirmation questions
    for resume fields requiring verification.

    Uses ONLY employer's stored AI key.
    No global Gemini key fallback.
    """

    # ---------------- EXTRACT RISKY FIELDS ----------------
    risky_fields = (
        list(change_summary.get("added", {}).keys()) +
        list(change_summary.get("modified", {}).keys())
    )

    if not risky_fields:
        return []

    # ---------------- AI PROMPT (UNCHANGED) ----------------
    prompt = f"""
You are assisting employers with resume verification.

IMPORTANT RULES:
- Use neutral, professional HR language
- Do NOT imply the candidate made changes
- Do NOT ask "why" or "what was changed"
- Ask for confirmation of information only
- Assume changes may be system-related

TASK:
Generate 2–3 short confirmation questions.
One question per line.
No bullets, no numbering, no explanations.

Fields requiring confirmation:
{", ".join(risky_fields)}
"""

    # ---------------- EMPLOYER KEY ONLY ----------------
    employer_api_key = get_effective_gemini_key(
        employer_id=employer_id
    )
    model = getattr(settings, "GEMINI_MODEL", None)

    if employer_api_key and model:
        try:
            text = call_gemini_generate(
                prompt=prompt,
                api_key=employer_api_key,
                model_name=model
            )

            questions = []
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue

                # Defensive cleanup
                line = line.lstrip("-•0123456789. ").strip()

                if len(line) > 10:
                    questions.append(line)

            return questions[:3]

        except Exception as e:
            logger.warning(
                "Employer AI verification questions failed (employer_id=%s): %s",
                employer_id,
                e
            )

    # ---------------- SAFE FALLBACK (NO AI USED) ----------------
    return [
        f"For verification purposes, could you please confirm your {field} details?"
        for field in risky_fields[:2]
    ]
