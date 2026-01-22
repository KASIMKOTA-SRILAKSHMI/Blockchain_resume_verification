from django.conf import settings
from aiapp.models import UserAISettings
import logging

logger = logging.getLogger(__name__)

# def get_effective_gemini_key(user_id: int | None) -> str | None:
#     """
#     Priority:
#     1. User-specific encrypted key (ONLY if status == 'active')
#     2. settings.GEMINI_API_KEY (fallback)
#     """

#     if user_id:
#         settings_row = (
#             UserAISettings.objects
#             .filter(user_id=user_id)
#             .only("encrypted_gemini_key", "status")
#             .first()
#         )

#         # ✅ Use user key ONLY if active
#         if (
#             settings_row
#             and settings_row.encrypted_gemini_key
#             and settings_row.status == "active"
#         ):
#             try:
#                 return decrypt_value(settings_row.encrypted_gemini_key)
#             except Exception:
#                 logger.exception(
#                     "Failed to decrypt user AI key (user_id=%s)", user_id
#                 )

#         # 🔕 Key exists but not usable
#         if settings_row and settings_row.status != "active":
#             logger.info(
#                 "User AI key ignored due to status=%s (user_id=%s)",
#                 settings_row.status,
#                 user_id,
#             )

#     # 🔁 Fallback to global key
#     return getattr(settings, "GEMINI_API_KEY", None)

# def get_effective_gemini_key(user_id: int | None) -> str | None:
#     """
#     Returns the decrypted Gemini API key ONLY if:
#     - user_id is provided
#     - a UserAISettings row exists
#     - encrypted key exists
#     - status == 'active'

#     Returns None in all other cases.
#     """

#     if not user_id:
#         return None

#     settings_row = (
#         UserAISettings.objects
#         .filter(user_id=user_id)
#         .only("encrypted_gemini_key", "status")
#         .first()
#     )

#     # ❌ No AI settings saved
#     if not settings_row:
#         return None

#     # ❌ Key exists but not active
#     if settings_row.status != "active":
#         logger.info(
#             "User AI key ignored due to status=%s (user_id=%s)",
#             settings_row.status,
#             user_id,
#         )
#         return None

#     # ❌ No key stored
#     if not settings_row.encrypted_gemini_key:
#         return None

#     # ✅ Decrypt and return key
#     try:
#         return decrypt_value(settings_row.encrypted_gemini_key)
#     except Exception:
#         logger.exception(
#             "Failed to decrypt user AI key (user_id=%s)", user_id
#         )
#         return None




def get_effective_gemini_key(
    *,
    user_id: int | None = None,
    employer_id: int | None = None
) -> str | None:
    """
    Returns decrypted Gemini API key ONLY if:
    - matching UserAISettings exists
    - encrypted key exists
    - status == 'active'
    """

    qs = UserAISettings.objects.only(
        "encrypted_gemini_key", "status"
    )

    settings_row = None

    # 🔹 1. Prefer employer key if present
    if employer_id:
        settings_row = qs.filter(employer_id=employer_id).first()

    # 🔹 2. Fallback to user key
    if not settings_row and user_id:
        settings_row = qs.filter(user_id=user_id).first()

    if not settings_row:
        return None

    if settings_row.status != "active":
        logger.info(
            "AI key ignored due to status=%s (user_id=%s, employer_id=%s)",
            settings_row.status,
            user_id,
            employer_id
        )
        return None

    if not settings_row.encrypted_gemini_key:
        return None

    try:
        return decrypt_value(settings_row.encrypted_gemini_key)
    except Exception:
        logger.exception(
            "Failed to decrypt AI key (user_id=%s, employer_id=%s)",
            user_id,
            employer_id
        )
        return None

from cryptography.fernet import Fernet
from django.conf import settings

fernet = Fernet(settings.AI_KEY_SECRET)
def decrypt_value(enc: str) -> str:
    return fernet.decrypt(enc.encode()).decode()
def encrypt_value(key: str) -> str:
    return fernet.encrypt(key.encode()).decode()