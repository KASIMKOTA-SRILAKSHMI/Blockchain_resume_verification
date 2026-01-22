# userapp/signals.py
import logging
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Resume
from userapp.utils.helpers import canonicalize, sha256_hex_lower, safe_load

logger = logging.getLogger(__name__)


def _build_canonical_from_instance(instance: Resume) -> str:
    """
    Build the canonical JSON string from a Resume instance.
    Mirrors the canonical_obj used in create_resume view.
    """
    try:
        def _maybe_load(val):
            try:
                return safe_load(val) if isinstance(val, str) else val
            except Exception:
                return val

        canonical_obj = {
            "fullName": getattr(instance, "fullName", "") or "",
            "title": getattr(instance, "title", "") or "",
            "email": getattr(instance, "email", "") or "",
            "phone": getattr(instance, "phone", "") or "",
            "location": getattr(instance, "location", "") or "",
            "summary": getattr(instance, "summary", "") or "",
            "linkedin": getattr(instance, "linkedin", "") or "",
            "github": getattr(instance, "github", "") or "",
            "education": _maybe_load(getattr(instance, "education", []) or []),
            "experience": _maybe_load(getattr(instance, "experience", []) or []),
            "projects": _maybe_load(getattr(instance, "projects", []) or []),
            "skills": _maybe_load(getattr(instance, "skills", []) or []),
            "languages": _maybe_load(getattr(instance, "languages", []) or []),
            "certifications": _maybe_load(getattr(instance, "certifications", []) or []),
            "achievements": _maybe_load(getattr(instance, "achievements", []) or []),
        }

        canonical_json = canonicalize(canonical_obj)
        return canonical_json
    except Exception as ex:
        logger.exception("Failed to build canonical JSON for Resume(id=%s): %s", getattr(instance, "id", None), ex)
        return canonicalize({})


@receiver(post_save, sender=Resume)
def recalc_local_hash_on_save(sender, instance: Resume, created: bool, **kwargs):
    """
    Recalculate local_hash when a Resume is saved.
    Use update() to avoid recursion (post_save retrigger).
    """
    try:
        canonical_json = _build_canonical_from_instance(instance)
        new_hash = sha256_hex_lower(canonical_json)

        if isinstance(new_hash, str):
            new_hash = new_hash.lower().lstrip("0x")

        current = (instance.local_hash or "").lower().lstrip("0x")

        if current != new_hash:
            # update without triggering post_save again
            Resume.objects.filter(pk=instance.pk).update(local_hash=new_hash)
            logger.info("Updated local_hash for Resume(id=%s) (was=%s now=%s)", instance.pk, current, new_hash)
    except Exception as ex:
        logger.exception("Error recalculating local_hash for Resume(id=%s): %s", getattr(instance, "id", None), ex)
