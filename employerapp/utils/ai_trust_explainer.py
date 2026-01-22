import logging
from aiapp.gemini_helpers import call_gemini_generate
from aiapp.utils.key import get_effective_gemini_key
from django.conf import settings

logger = logging.getLogger(__name__)


def generate_trust_explanation(
    *,
    employer_id,
    verified,
    tampered,
    trust_score,
    change_summary,
    field_mismatches
):
    """
    Generates a concise, employer-facing trust explanation.
    Uses ONLY the employer's AI key.
    """

    # 🔒 Normalize changed fields
    changed_fields = set()
    changed_fields.update(change_summary.get("added", {}).keys())
    changed_fields.update(change_summary.get("modified", {}).keys())
    changed_fields.update(change_summary.get("removed", {}).keys())

    changed_fields_list = list(changed_fields)[:5]  # cap to avoid noise

    prompt = f"""
You are an AI hiring assistant helping an employer make a decision.

STRICT RULES:
- Maximum 3 short sections
- Simple, non-technical language
- No blockchain explanation
- No repetition
- No greetings
- No extra commentary

OUTPUT FORMAT (EXACT):

Explanation:
<1 sentence>

Changed Fields:
- <field name>
- <field name>

Recommendation:
<1 clear hiring recommendation>

DATA:
Verified: {verified}
Tampered: {tampered}
Trust Score: {trust_score.get("score")} / 100
Risk Level: {trust_score.get("level")}
Changed Fields: {changed_fields_list}
"""

    # 🔑 EMPLOYER KEY ONLY
    employer_api_key = get_effective_gemini_key(employer_id=employer_id)
    model = getattr(settings, "GEMINI_MODEL", None)

    if employer_api_key and model:
        try:
            ai_text = call_gemini_generate(
                prompt,
                api_key=employer_api_key,
                model_name=model
            )

            return ai_text.strip()

        except Exception as e:
            logger.warning(
                "Employer AI explanation failed (employer_id=%s): %s",
                employer_id,
                e
            )

    # 🔁 SAFE FALLBACK (NO AI, SAME CONTENT)
    if tampered:
        return (
            "Explanation:\n"
            "Resume content was changed after application.\n\n"
            "Changed Fields:\n"
            + ("\n".join(f"- {f}" for f in changed_fields_list) or "- None")
            + "\n\nRecommendation:\n"
            "Review original resume before proceeding."
        )

    return (
        "Explanation:\n"
        "Resume integrity is intact with no risky changes.\n\n"
        "Changed Fields:\n"
        "- None\n\n"
        "Recommendation:\n"
        "Safe to proceed with interview."
    )
