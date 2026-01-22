
import json
import hashlib
import ast

def safe_load(val):
    """
    Safely convert a JSON-like string to Python object; otherwise return value unchanged.
    Accepts JSON strings (lists/dicts) or Python repr lists from forms.
    """
    if val is None:
        return val
    if isinstance(val, (list, dict)):
        return val
    if isinstance(val, str):
        s = val.strip()
        # try JSON first
        try:
            return json.loads(s)
        except Exception:
            pass
        # fallback: try literal_eval (for Python-list repr)
        try:
            return ast.literal_eval(s)
        except Exception:
            pass
    return val


def canonicalize(obj):
    """
    Produce a deterministic canonical JSON string for hashing.
    Uses separators and sorted keys to ensure stable output across saves.
    """
    try:
        return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    except Exception:
        # last resort: convert simple repr
        return json.dumps(str(obj), separators=(",", ":"), sort_keys=False, ensure_ascii=False)


def sha256_hex_lower(s: str) -> str:
    """
    Compute SHA-256 hex digest (lowercase, no 0x) of the given string.
    Accepts str (will be encoded as utf-8).
    """
    if s is None:
        s = ""
    if not isinstance(s, (bytes, bytearray)):
        s = str(s).encode("utf-8")
    import hashlib
    return hashlib.sha256(s).hexdigest().lower()
