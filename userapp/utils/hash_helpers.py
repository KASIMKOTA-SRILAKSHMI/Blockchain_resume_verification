# yourapp/utils/hash_helpers.py
import json
import hashlib
from typing import Any, Dict, Iterable

def canonical_value(value: Any) -> str:
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, separators=(',', ':'), sort_keys=True, ensure_ascii=False)
    if value is None:
        return ""
    return str(value).strip()

def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def compute_field_hashes(data: Dict[str, Any], fields: Iterable[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for f in fields:
        val = data.get(f, "")
        canon = canonical_value(val)
        out[f] = sha256_hex(canon)
    return out

def compute_overall_hash_from_field_hashes(field_hashes: Dict[str, str]) -> str:
    canonical = json.dumps(field_hashes, separators=(',', ':'), sort_keys=True, ensure_ascii=False)
    return sha256_hex(canonical)
# blockchain_utils/hash_helpers.py

import ast
import json
from web3 import Web3
from hexbytes import HexBytes


def normalize_hex_no0x(value):
    """Convert any bytes/hex/str to a clean lowercase hex string without 0x."""
    if not value:
        return None

    try:
        if hasattr(value, "hex") and not isinstance(value, str):
            return value.hex().lower().lstrip("0x")
    except Exception:
        pass

    if isinstance(value, (bytes, bytearray)):
        return value.hex().lower()

    if isinstance(value, str):
        s = value.strip()
        if s.startswith('"') and s.endswith('"'):
            s = s[1:-1]

        # handle python byte literal
        if (s.startswith("b'") and s.endswith("'")) or (s.startswith('b"') and s.endswith('"')):
            try:
                b = ast.literal_eval(s)
                if isinstance(b, (bytes, bytearray)):
                    return b.hex().lower()
            except Exception:
                s = s[2:-1]

        cleaned = "".join(c for c in s.lower() if c in "0123456789abcdef")
        return cleaned or None

    # final fallback
    try:
        hx = Web3.toHex(value)
        return hx.lower().lstrip("0x")
    except Exception:
        return None


def extract_onchain_hex_from_receipt(receipt):
    """Find 32-byte hash inside logs or data field."""
    if not receipt:
        return None

    try:
        if isinstance(receipt, str):
            receipt = json.loads(receipt)
    except Exception:
        return None

    logs = receipt.get("logs", []) if isinstance(receipt, dict) else getattr(receipt, "logs", [])

    if not logs:
        return None

    for log in logs:
        data = log.get("data") if isinstance(log, dict) else getattr(log, "data", None)
        cand = normalize_hex_no0x(data)
        if cand and len(cand) >= 64:
            return cand[-64:]

        topics = log.get("topics") if isinstance(log, dict) else getattr(log, "topics", [])
        if topics:
            for t in topics:
                cand = normalize_hex_no0x(t)
                if cand and len(cand) >= 64:
                    return cand[-64:]

    return None
