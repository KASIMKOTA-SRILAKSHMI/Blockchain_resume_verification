import os
import json
import hashlib
import traceback
import logging
import binascii
import ast
from userapp.models import Resume, UserModel
from django.db import DatabaseError

from datetime import datetime
from types import SimpleNamespace
from urllib.parse import unquote

from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import HttpResponse, FileResponse, Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_exempt
from django.utils.safestring import mark_safe
from django.template.loader import render_to_string
from django.core.exceptions import FieldDoesNotExist
from django.utils.text import get_valid_filename
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string

import pdfkit
from web3 import Web3
from hexbytes import HexBytes

from bson import ObjectId

# models
from mainapp.models import UserModel
from userapp.models import Resume, ResumeAnchor  # ResumeAnchor must exist (you added it)
from employerapp.models import JobPosting as LocalJobPosting, JobPosting as EmployerJobPosting

# web3 helpers (do NOT call RPC during import)
from blockchain.web3_conn import web3, is_connected, get_contract
try:
    from userapp.utils.web3_helpers import send_add_entry_tx_from_hex, send_add_entry_tx, extract_vc_hash_from_receipt
except Exception:
    send_add_entry_tx_from_hex = None
    send_add_entry_tx = None
    extract_vc_hash_from_receipt = None

logger = logging.getLogger(__name__)

# ---------------- Utility helpers (kept/cleaned) ----------------
def safe_load(value):
    if value is None or value == "":
        return []
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except Exception:
        if isinstance(value, str) and "," in value:
            return [s.strip() for s in value.split(",") if s.strip()]
        return [value] if value else []

def canonicalize(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def sha256_hex_lower(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest().lower()

def _normalize_for_json(obj):
    if isinstance(obj, (HexBytes, bytes, bytearray)):
        try:
            return obj.hex()
        except Exception:
            return str(obj)
    if hasattr(obj, "items"):
        return {str(k): _normalize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_normalize_for_json(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    try:
        return str(obj)
    except Exception:
        return None

def _receipt_to_jsonish(receipt):
    def safe_val(v):
        if v is None:
            return None
        if hasattr(v, "hex"):
            try:
                return v.hex()
            except Exception:
                pass
        if isinstance(v, (bytes, bytearray)):
            try:
                return v.hex()
            except Exception:
                return str(v)
        if isinstance(v, dict):
            return {k: safe_val(val) for k, val in v.items()}
        if isinstance(v, (list, tuple)):
            return [safe_val(x) for x in v]
        if isinstance(v, (str, int, float, bool)):
            return v
        try:
            return str(v)
        except Exception:
            return None

    nr = {}
    txh = getattr(receipt, "transactionHash", None) or (receipt.get("transactionHash") if isinstance(receipt, dict) else None)
    nr["transactionHash"] = safe_val(txh)
    bn = getattr(receipt, "blockNumber", None) or (receipt.get("blockNumber") if isinstance(receipt, dict) else None)
    nr["blockNumber"] = safe_val(bn)
    for k in ("status", "gasUsed", "cumulativeGasUsed", "logsBloom"):
        v = getattr(receipt, k, None) or (receipt.get(k) if isinstance(receipt, dict) else None)
        nr[k] = safe_val(v)
    logs = getattr(receipt, "logs", None) or (receipt.get("logs") if isinstance(receipt, dict) else None) or []
    nr["logs"] = [safe_val(lg) for lg in logs]
    return nr

def _safe_to_hex_lower_no0x(value):
    if value is None:
        return None
    try:
        if isinstance(value, (bytes, bytearray, HexBytes)) or hasattr(value, "hex"):
            try:
                hex_str = value.hex()
            except Exception:
                hex_str = binascii.hexlify(bytes(value)).decode()
            return hex_str.lower().lstrip("0x")
    except Exception:
        pass
    try:
        if isinstance(value, int):
            return format(value, "x").lower()
    except Exception:
        pass
    try:
        if isinstance(value, str):
            s = value.strip()
            if s.startswith('"') and s.endswith('"'):
                s = s[1:-1]
            if (s.startswith("b'") and s.endswith("'")) or (s.startswith('b"') and s.endswith('"')):
                try:
                    b = ast.literal_eval(s)
                    if isinstance(b, (bytes, bytearray)):
                        return bytes(b).hex().lower()
                except Exception:
                    s = s[2:].strip("'\"")
            return s.lower().lstrip("0x")
    except Exception:
        pass
    try:
        hx = Web3.toHex(value)
        return hx.lower().lstrip("0x")
    except Exception:
        pass
    return None

def _extract_onchain_hex_from_receipt(receipt):
    if not receipt:
        return None
    r = receipt
    if isinstance(receipt, str):
        try:
            r = json.loads(receipt)
        except Exception:
            r = None
    logs = None
    if isinstance(r, dict):
        logs = r.get("logs", [])
    else:
        logs = getattr(r, "logs", None)
    if not logs:
        return None
    for log in logs:
        if isinstance(log, dict):
            data = log.get("data")
            topics = log.get("topics", [])
        else:
            data = getattr(log, "data", None)
            topics = getattr(log, "topics", []) or []
        cand = _safe_to_hex_lower_no0x(data)
        if cand and len(cand) >= 64:
            return ''.join(ch for ch in cand[-64:].lower() if ch in "0123456789abcdef")
        if topics:
            for t in topics:
                cand = _safe_to_hex_lower_no0x(t)
                if cand and len(cand) >= 64:
                    return ''.join(ch for ch in cand[-64:].lower() if ch in "0123456789abcdef")
    return None

def block_timestamp_to_datetime(w3: Web3, block_number: int):
    block = w3.eth.get_block(block_number)
    ts = block.timestamp
    return timezone.make_aware(datetime.fromtimestamp(ts))

# ---------------- web3 anchoring helper (already in your file) ----------------
def anchor_resume_onchain(resume, user_id):
    """
    Anchor a Resume instance on-chain using existing helper functions.
    Returns (tx_hash_hex, normalized_onchain_hash, normalized_receipt_dict, chain_name, raw_receipt)
    """
    user_hash = hashlib.sha256(str(user_id).encode()).hexdigest()
    result = None

    try:
        if callable(send_add_entry_tx_from_hex):
            result = send_add_entry_tx_from_hex(user_hash, resume.resume_hash, wait_receipt=True)
        elif callable(send_add_entry_tx):
            result = send_add_entry_tx(bytes.fromhex(user_hash), bytes.fromhex(resume.resume_hash), wait_receipt=True)
        else:
            result = None
    except TypeError:
        if callable(send_add_entry_tx_from_hex):
            result = send_add_entry_tx_from_hex(user_hash, resume.resume_hash)
        elif callable(send_add_entry_tx):
            result = send_add_entry_tx(bytes.fromhex(user_hash), bytes.fromhex(resume.resume_hash))
        else:
            result = None

    tx_hash_hex = None
    receipt = None
    chain_name = None

    if isinstance(result, dict):
        tx_candidate = result.get("tx_hash") or result.get("transactionHash") or result.get("txHash")
        receipt = result.get("receipt") or result.get("tx_receipt") or result.get("transaction_receipt")
        chain_name = result.get("chain") or result.get("network")
        if tx_candidate:
            tx_hash_hex = Web3.toHex(tx_candidate) if isinstance(tx_candidate, (bytes, HexBytes)) else str(tx_candidate)
    elif hasattr(result, "transactionHash"):
        receipt = result
        txh = getattr(result, "transactionHash")
        tx_hash_hex = txh.hex() if hasattr(txh, "hex") else str(txh)
    elif isinstance(result, (bytes, HexBytes)):
        tx_hash_hex = Web3.toHex(result)
    elif isinstance(result, str):
        tx_hash_hex = result
    elif hasattr(result, "hex"):
        try:
            tx_hash_hex = result.hex()
        except Exception:
            tx_hash_hex = None

    if tx_hash_hex and not receipt:
        if not tx_hash_hex.startswith("0x"):
            tx_hash_hex = "0x" + tx_hash_hex
        receipt_obj = web3.eth.wait_for_transaction_receipt(tx_hash_hex, timeout=120)
        receipt = receipt_obj

    if not tx_hash_hex and not receipt:
        raise RuntimeError(f"Anchoring failed: unexpected helper return value: {repr(result)}")

    normalized_receipt = None
    try:
        normalized_receipt = _normalize_for_json(receipt) if receipt is not None else None
    except Exception:
        try:
            normalized_receipt = _receipt_to_jsonish(receipt)
        except Exception:
            try:
                normalized_receipt = dict(receipt)
            except Exception:
                normalized_receipt = str(receipt) if receipt is not None else None

    onchain_candidate = None
    try:
        search_receipt = normalized_receipt if isinstance(normalized_receipt, dict) else (dict(receipt) if hasattr(receipt, "__iter__") else receipt)
        onchain_candidate = _extract_onchain_hex_from_receipt(search_receipt)
        if onchain_candidate:
            onchain_candidate = ''.join(ch for ch in onchain_candidate.lower() if ch in "0123456789abcdef")
            if len(onchain_candidate) < 64:
                onchain_candidate = onchain_candidate.rjust(64, "0")
            elif len(onchain_candidate) > 64:
                onchain_candidate = onchain_candidate[-64:]
    except Exception:
        logger.exception("Error extracting onchain hash from receipt")

    return tx_hash_hex, onchain_candidate, normalized_receipt, chain_name, receipt

# ---------------- New helper: record_anchor_for_resume ----------------

@transaction.atomic
def record_anchor_for_resume(resume_or_id, user_id):
    """
    Anchor a Resume (via anchor_resume_onchain helper), create ResumeAnchor,
    and persist tx/receipt/block metadata including block_hash to both ResumeAnchor and Resume.

    Returns the created ResumeAnchor instance. Raises on critical failures.
    """
    # resolve resume instance (select_for_update to ensure atomicity)
    if isinstance(resume_or_id, Resume):
        resume = resume_or_id
    else:
        resume = Resume.objects.select_for_update().get(pk=resume_or_id)

    # call anchoring helper which performs the tx and returns (tx_hash_hex, onchain_candidate, normalized_receipt, chain_name, raw_receipt)
    try:
        tx_hash_hex, onchain_candidate, normalized_receipt, chain_name, raw_receipt = anchor_resume_onchain(resume, user_id)
    except Exception:
        logger.exception("anchor_resume_onchain failed for resume %s", getattr(resume, "pk", None))
        raise

    # Normalize tx hash string
    try:
        if tx_hash_hex:
            tx_hash_hex = str(tx_hash_hex)
            if not tx_hash_hex.startswith("0x"):
                tx_hash_hex = "0x" + tx_hash_hex
    except Exception:
        tx_hash_hex = None

    # Ensure normalized_receipt is a dict if possible
    try:
        if isinstance(normalized_receipt, str):
            try:
                normalized_receipt = json.loads(normalized_receipt)
            except Exception:
                pass
    except Exception:
        pass

    # Helper to normalize block hash to 0x... hex string (accept bytes/hex/str)
    def _normalize_block_hash(candidate):
        if candidate is None:
            return None
        try:
            # bytes-like
            if isinstance(candidate, (bytes, bytearray, HexBytes)):
                try:
                    bh = Web3.toHex(candidate)
                except Exception:
                    bh = candidate.hex()
                return bh if bh.startswith("0x") else "0x" + bh
            # hex string maybe without 0x
            if isinstance(candidate, str):
                s = candidate.strip()
                if s == "":
                    return None
                return s if s.startswith("0x") else "0x" + s
            # dict/other - ignore
            return None
        except Exception:
            return None

    # Extract block_number and block_hash from normalized_receipt or raw_receipt
    block_number = None
    block_hash = None
    try:
        # first try normalized_receipt if dict-like
        if isinstance(normalized_receipt, dict):
            # blockNumber may be hex string or int
            bn = normalized_receipt.get("blockNumber") or normalized_receipt.get("block_number")
            if isinstance(bn, str) and bn.startswith("0x"):
                try:
                    block_number = int(bn, 16)
                except Exception:
                    block_number = None
            else:
                try:
                    block_number = int(bn) if bn is not None else None
                except Exception:
                    block_number = None

            # extract blockHash
            bh = normalized_receipt.get("blockHash") or normalized_receipt.get("block_hash")
            block_hash = _normalize_block_hash(bh)

            # gasUsed -> resume.gas_used (defensive)
            try:
                gu = normalized_receipt.get("gasUsed")
                if gu is not None:
                    resume.gas_used = int(gu) if not isinstance(gu, int) else gu
            except Exception:
                pass

        # if block_hash still missing, try raw_receipt shapes (attr-like)
        if not block_hash and raw_receipt is not None:
            try:
                # raw_receipt may be attr-like with blockHash or dict-like
                if isinstance(raw_receipt, dict):
                    bh2 = raw_receipt.get("blockHash") or raw_receipt.get("block_hash")
                else:
                    bh2 = getattr(raw_receipt, "blockHash", None) or getattr(raw_receipt, "block_hash", None)
                block_hash = _normalize_block_hash(bh2)
            except Exception:
                block_hash = None

        # if still missing, try to extract from receipt logs/topics using helper if available
        if not block_hash:
            try:
                # best-effort: if normalized_receipt exists, maybe receipts contain hex in logs
                # reuse previously defined function if present or fallback to simple search
                candidate = None
                if isinstance(normalized_receipt, dict):
                    # look for blockHash-like keys anywhere (rare)
                    for k in ("blockHash", "block_hash"):
                        if k in normalized_receipt and normalized_receipt[k]:
                            candidate = normalized_receipt[k]
                            break
                if candidate:
                    block_hash = _normalize_block_hash(candidate)
            except Exception:
                block_hash = None

    except Exception:
        logger.exception("Error extracting block number / block hash from receipt for resume %s", getattr(resume, "pk", None))

    # If block_number missing but tx_hash present and node available, try to wait_for_receipt/get_transaction_receipt
    try:
        if (block_number is None or block_hash is None) and tx_hash_hex and callable(is_connected) and is_connected():
            try:
                # prefer a lightweight fetch: get_transaction_receipt
                rec = web3.eth.get_transaction_receipt(tx_hash_hex)
                if rec:
                    # rec could be attr-like; convert
                    rdict = _normalize_for_json(rec) if " _normalize_for_json" in globals() else None
                    # fallback to direct attr access
                    try:
                        # blockNumber
                        bn2 = getattr(rec, "blockNumber", None) or (rec.get("blockNumber") if isinstance(rec, dict) else None)
                        if isinstance(bn2, str) and bn2.startswith("0x"):
                            block_number = int(bn2, 16)
                        else:
                            block_number = int(bn2) if bn2 is not None else block_number
                    except Exception:
                        pass
                    try:
                        bh2 = getattr(rec, "blockHash", None) or (rec.get("blockHash") if isinstance(rec, dict) else None)
                        bh_norm = _normalize_block_hash(bh2)
                        if bh_norm:
                            block_hash = bh_norm
                    except Exception:
                        pass
            except Exception:
                # node may not have record/history or RPC unavailable - ignore
                pass
    except Exception:
        logger.exception("Secondary receipt fetch failed for resume %s", getattr(resume, "pk", None))
     # --- FETCH BLOCK TIMESTAMP ---
    block_dt = None
    try:
        if block_number is not None and callable(is_connected) and is_connected():
            blk = web3.eth.get_block(int(block_number))
            ts = blk.get("timestamp") if isinstance(blk, dict) else getattr(blk, "timestamp", None)
            if ts is not None:
                block_dt = timezone.make_aware(datetime.fromtimestamp(int(ts)))
    except Exception:
        logger.exception("Failed to fetch block timestamp")

    # Create the ResumeAnchor record with the best-known values (guarantee saving block_hash if we have it)
    try:
        anchor = ResumeAnchor.objects.create(
            resume=resume,
            tx_hash=tx_hash_hex or None,
            onchain_hash=(onchain_candidate or None),
            block_number=block_number,
            block_hash=(block_hash or None),
            block_timestamp=(getattr(resume, "block_timestamp", None)),
            gas_used=resume.gas_used,
            from_address=resume.from_address,
            to_address=resume.to_address,
            receipt=(normalized_receipt or None)
        )
    except Exception:
        logger.exception("Failed to create ResumeAnchor for resume %s", getattr(resume, "pk", None))
        raise

    # Update resume fields: tx_hash, onchain_hash, block_number, block_hash, tx_receipt, and attempt to populate tx-level fields via RPC
    try:
        changed = False

        if tx_hash_hex and tx_hash_hex != getattr(resume, "tx_hash", None):
            resume.tx_hash = tx_hash_hex
            changed = True

        if onchain_candidate and onchain_candidate != getattr(resume, "onchain_hash", None):
            resume.onchain_hash = onchain_candidate
            changed = True

        if block_number is not None and block_number != getattr(resume, "block_number", None):
            resume.block_number = block_number
            changed = True

        if block_hash and block_hash != getattr(resume, "block_hash", None):
            resume.block_hash = block_hash
            changed = True

        if normalized_receipt is not None and normalized_receipt != getattr(resume, "tx_receipt", None):
            resume.tx_receipt = normalized_receipt
            changed = True

        # Try to get tx object from RPC to extract from/to/gas/nonce/gas_limit
        try:
            txobj = None
            if tx_hash_hex and callable(is_connected) and is_connected():
                try:
                    txobj = web3.eth.get_transaction(tx_hash_hex)
                except Exception:
                    txobj = None

            if txobj:
                # extract fields defensively
                try:
                    tx_from = txobj.get("from") if isinstance(txobj, dict) else getattr(txobj, "from", None)
                    tx_to = txobj.get("to") if isinstance(txobj, dict) else getattr(txobj, "to", None)
                    tx_gas = txobj.get("gas") if isinstance(txobj, dict) else getattr(txobj, "gas", None)
                    tx_nonce = txobj.get("nonce") if isinstance(txobj, dict) else getattr(txobj, "nonce", None)
                except Exception:
                    tx_from = tx_to = tx_gas = tx_nonce = None

                if tx_from and tx_from != getattr(resume, "from_address", None):
                    resume.from_address = tx_from
                    changed = True
                if tx_to and tx_to != getattr(resume, "to_address", None):
                    resume.to_address = tx_to
                    changed = True
                if tx_gas is not None:
                    try:
                        resume.gas_limit = int(tx_gas) if not isinstance(tx_gas, int) else tx_gas
                        changed = True
                    except Exception:
                        pass
                if tx_nonce is not None:
                    try:
                        resume.nonce = int(tx_nonce) if not isinstance(tx_nonce, int) else tx_nonce
                        changed = True
                    except Exception:
                        pass
        except Exception:
            logger.exception("Error fetching tx object for resume %s", getattr(resume, "pk", None))

        # If block_timestamp missing but we have a block_number and RPC available, attempt to fetch block timestamp
        try:
            if getattr(resume, "block_timestamp", None) is None and resume.block_number is not None and callable(is_connected) and is_connected():
                try:
                    blk = web3.eth.get_block(int(resume.block_number))
                    ts = getattr(blk, "timestamp", None) or (blk.get("timestamp") if isinstance(blk, dict) else None)
                    if ts is not None:
                        resume.block_timestamp = timezone.make_aware(datetime.fromtimestamp(int(ts)))
                        changed = True
                except Exception:
                    pass
        except Exception:
            logger.exception("Failed to populate block_timestamp for resume %s", getattr(resume, "pk", None))

        # Attempt update_chain_verification if such convenience exists (best-effort)
        try:
            check_onchain = onchain_candidate or getattr(resume, "onchain_hash", None)
            if hasattr(resume, "update_chain_verification"):
                resume.update_chain_verification(onchain_hash=check_onchain)
        except Exception:
            logger.exception("update_chain_verification failed for resume %s", getattr(resume, "pk", None))

        # Persist changed fields only (safe list)
        if changed:
            save_fields = [
                "tx_hash", "onchain_hash", "block_number", "block_hash", "block_timestamp", "tx_receipt",
                "from_address", "to_address", "gas_used", "gas_limit", "nonce", "verified_on_chain"
            ]
            existing_save_fields = []
            for f in save_fields:
                try:
                    resume._meta.get_field(f)
                    existing_save_fields.append(f)
                except Exception:
                    # skip fields not present on model
                    pass

            if existing_save_fields:
                resume.save(update_fields=existing_save_fields)
            else:
                resume.save()
    except Exception:
        logger.exception("Failed to update Resume model after anchoring for resume %s", getattr(resume, "pk", None))
        # important: re-raise to rollback anchor creation (atomic) if you prefer strictness,
        # but here we let anchor persist and bubble up partial failure.
        raise

    return anchor


# ---------------- Jobseeker dashboard & profile ----------------
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from userapp.models import UserModel, Resume, JobApplication, Notification



def jobseeker_dashboard(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    user = get_object_or_404(UserModel, pk=user_id)

    resume = (
        Resume.objects
        .filter(owner=user, is_latest=True)
        .order_by("-updated_at")
        .first()
    )

    total_jobs = EmployerJobPosting.objects.filter(is_active=True).count()

    applied_count = JobApplication.objects.filter(user=user).count()
    shortlisted_count = JobApplication.objects.filter(
    user=user,
    status__iexact="shortlisted"
    ).count()

    recent_apps = (
        JobApplication.objects
        .filter(user=user)
        .select_related("job")
        .order_by("-applied_at")[:5]
    )

    # ---------------- 🔔 NOTIFICATIONS ----------------
    notifications = (
        Notification.objects
        .filter(user=user)
        .order_by("-created_at")[:5]
    )

    unread_notifications_count = Notification.objects.filter(
        user=user,
        is_read=False
    ).count()

    # ---------------- PROFILE COMPLETION ----------------
    profile_pct = int(
        (
            sum([
                bool(user.user_name),
                bool(user.user_email),
                bool(user.user_contact),
                bool(user.user_age),
                bool(user.user_address),
                bool(resume),
            ]) / 6
        ) * 100
    )

    context = {
        "user": user,
        "resume": resume,
        "total_jobs": total_jobs,
        "applied_count": applied_count,
        "recent_apps": recent_apps,
        "profile_pct": profile_pct,
        "resumes_count": Resume.objects.filter(owner=user).count(),
        "shortlisted_count": shortlisted_count,


        # 🔔 Notifications
        "notifications": notifications,
        "unread_notifications_count": unread_notifications_count,
    }

    return render(request, "jobseeker_dashboard.html", context)
def mark_notification_read(request, notification_id):
    notif = get_object_or_404(Notification, pk=notification_id)
    notif.is_read = True
    notif.save()
    return redirect(notif.link or "jobseeker_dashboard")
from aiapp.models import UserAISettings

def jobseeker_profile(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("jobseeker_login")

    user = get_object_or_404(UserModel, user_id=user_id)

    # -------------------------------
    # 🤖 GEMINI AI STATUS LOGIC
    # -------------------------------
    ai_status = "not_set"   # default

    ai_settings = UserAISettings.objects.filter(user=user).first()

    if ai_settings and ai_settings.has_key():
        if ai_settings.status == "quota_exceeded":
            ai_status = "quota"
        elif ai_settings.status == "invalid":
            ai_status = "invalid"
        else:
            ai_status = "active"

    # -------------------------------
    # PROFILE UPDATE LOGIC
    # -------------------------------
    if request.method == "POST":
        user.user_name = request.POST.get("username")
        user.user_age = request.POST.get("age")
        user.user_address = request.POST.get("address")
        user.user_contact = request.POST.get("mobile_number")

        new_password = request.POST.get("password")
        if new_password:
            user.user_password = new_password

        if request.FILES.get("profilepic"):
            user.user_image = request.FILES.get("profilepic")

        user.save()
        messages.success(request, "Profile Updated Successfully!")
        return redirect("jobseeker_profile")

    return render(
        request,
        "jobseeker_profile.html",
        {
            "i": user,
            "ai_status": ai_status,   # ✅ IMPORTANT
        }
    )

from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from aiapp.models import UserAISettings

def ai_settings_view(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("jobseeker_login")

    ai_settings = UserAISettings.objects.filter(user_id=user_id).first()

    status = "not_set"
    if ai_settings:
        if ai_settings.encrypted_gemini_key:
            status = ai_settings.status or "active"

    return render(
        request,
        "user/ai_settings.html",
        {
            "ai_status": status
        }
    )



# ---------------- feedback view (vader sentiment) ----------------
import nltk
nltk.data.path.append(r"C:\Users\Admin\AppData\Roaming\nltk_data")
try:
    nltk.data.find('sentiment/vader_lexicon.zip')
except LookupError:
    nltk.download('vader_lexicon', download_dir=r"C:\Users\Admin\AppData\Roaming\nltk_data")
from nltk.sentiment.vader import SentimentIntensityAnalyzer

def feedback_view(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "You must be logged in to give feedback.")
        return redirect("jobseeker_login")

    user = UserModel.objects.get(user_id=user_id)

    if request.method == "POST":
        rating = request.POST.get("rating")
        review = request.POST.get("review")

        if not rating or not review:
            messages.warning(request, "Enter all fields!")
            return render(request, "feedback.html")

        sid = SentimentIntensityAnalyzer()
        score = sid.polarity_scores(review)
        compound = score["compound"]

        if compound >= 0.5:
            sentiment = "very positive"
        elif 0.05 <= compound < 0.5:
            sentiment = "positive"
        elif -0.05 < compound < 0.05:
            sentiment = "neutral"
        elif -0.5 < compound <= -0.05:
            sentiment = "negative"
        else:
            sentiment = "very negative"

        from userapp.models import Feedback
        Feedback.objects.create(
            Rating=rating,
            Review=review,
            Sentiment=sentiment,
            Reviewer=user
        )

        messages.success(request, "Feedback recorded successfully")
        return redirect("feedback")

    return render(request, "feedback.html")

def edit_profile(request):
    return render(request, "edit_profile.html")

def userlogout(request):
    if "user_id" in request.session:
        del request.session["user_id"]
    messages.success(request, "Logged out successfully!")
    return redirect("jobseeker_login")
def safe_load(val, default):
    if val is None:
        return default
    if isinstance(val, (list, dict)):
        return val
    try:
        return json.loads(val)
    except Exception:
        return default

# ---------------- create_resume, my_resume, view_resume, verify_resume, edit_resume ----------------
import json
import hashlib
import traceback
from web3 import Web3
from hexbytes import HexBytes
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils.safestring import mark_safe

# CREATE RESUME (create new group / version=1)
def create_resume(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    # ----------------------------
    # Resolve user (Djongo-safe)
    # ----------------------------
    owner = None
    try:
        owner = UserModel.objects.get(pk=user_id)
    except UserModel.DoesNotExist:
        try:
            owner = UserModel.objects.get(user_id=user_id)
        except Exception:
            owner = None
    except Exception:
        owner = None

    if not owner:
        messages.error(request, "User not found.")
        return redirect("jobseeker_login")

    if request.method == "POST":

        # ----------------------------
        # Basic fields
        # ----------------------------
        fullName = request.POST.get("fullName", "").strip()
        title = request.POST.get("title", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        location = request.POST.get("location", "").strip()
        summary = request.POST.get("summary", "").strip()
        linkedin = request.POST.get("linkedin", "").strip()
        github = request.POST.get("github", "").strip()

        # ----------------------------
        # JSON fields
        # ----------------------------
        education = safe_load(request.POST.get("education_json"), default=[])
        experience = safe_load(request.POST.get("experience_json"), default=[])
        projects = safe_load(request.POST.get("projects_json"), default=[])
        skills = safe_load(request.POST.get("skills_json"), default=[])
        languages = safe_load(request.POST.get("languages_json"), default=[])
        certifications = safe_load(request.POST.get("certifications_json"), default=[])
        achievements = safe_load(request.POST.get("achievements_json"), default=[])

        # ----------------------------
        # CREATE + SAVE (ONLY ONCE)
        # ----------------------------
        try:
            resume = Resume(
                owner=owner,
                fullName=fullName,
                title=title,
                email=email,
                phone=phone,
                location=location,
                summary=summary,
                linkedin=linkedin,
                github=github,
                education=education,
                experience=experience,
                projects=projects,
                skills=skills,
                languages=languages,
                certifications=certifications,
                achievements=achievements,
                is_latest=True,
            )

            # ✅ FIRST SAVE (hashing happens inside model.save)
            resume.save()

        except Exception:
            logger.exception("Failed to create Resume")
            messages.error(request, "Failed to save resume.")
            return redirect("my_resume")

        # ----------------------------
        # Mark as latest (NOW SAFE)
        # ----------------------------
        try:
            resume.mark_as_latest()
        except Exception:
            logger.exception("mark_as_latest failed for resume %s", resume.pk)

        # ----------------------------
        # Anchor to blockchain (best effort)
        # ----------------------------
        try:
            if not callable(is_connected) or not is_connected():
                messages.warning(
                    request,
                    "Resume saved locally but blockchain node not reachable."
                )
                return redirect("my_resume")

            anchor = record_anchor_for_resume(resume, owner.pk)

            messages.success(
                request,
                f"Resume created & anchored to blockchain (tx: {anchor.tx_hash})."
            )
            return redirect("my_resume")

        except Exception as e:
            logger.exception("Anchoring error")
            messages.error(
                request,
                "Resume saved but blockchain anchoring failed."
            )
            return redirect("my_resume")

    return render(request, "create_resume.html", {
    "resume": None,
    "resume_json": {
        "education": [],
        "experience": [],
        "projects": [],
        "skills": [],
        "languages": [],
        "certifications": [],
        "achievements": [],
    }
})



# userapp/views.py (or wherever you handle resumes)
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.db import transaction
from .models import Resume  # adjust import

from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.db import transaction
from django.contrib.auth.decorators import login_required  # optional
# import Resume, UserModel, logger as needed

def clone_resume_as_new_version(request, resume_id):
    """
    Create a new version of an existing resume (reuse same group_id).
    Uses session-based login (request.session['user_id']) consistent with create_resume.
    """
    # --- session login check (same style as create_resume) ---
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    # get original resume
    orig = get_object_or_404(Resume, id=resume_id)

    # ownership check — compare stored owner id with session user_id
    # NOTE: in your create_resume you used owner_id=user_id so orig.owner_id should equal that session value
    try:
        # cast types to be safe (session might be string)
        if str(orig.owner_id) != str(user_id):
            messages.error(request, "Not allowed to clone this resume.")
            return redirect("my_resume")
    except Exception:
        messages.error(request, "Ownership check failed.")
        return redirect("my_resume")

    # build new resume object by copying fields you want to keep
    new = Resume()
    new.owner_id = orig.owner_id  # keep same owner
    new.fullName = orig.fullName
    new.title = orig.title
    new.email = orig.email
    new.phone = orig.phone
    new.location = orig.location
    new.summary = orig.summary
    new.education = orig.education
    new.experience = orig.experience
    new.projects = orig.projects
    new.skills = orig.skills
    new.languages = orig.languages
    new.certifications = orig.certifications
    new.achievements = orig.achievements
    new.linkedin = orig.linkedin
    new.github = orig.github

    # versioning: keep same group_id and compute next version
    new.group_id = orig.group_id
    new.version = Resume.next_version_for_group(orig.group_id)
    new.is_latest = True

    # clear blockchain/anchor metadata so it can be re-anchored later
    new.onchain_hash = None
    new.tx_hash = None
    new.block_number = None
    new.block_hash = None
    new.block_timestamp = None
    new.tx_receipt = None
    new.verified_on_chain = False

    # save inside atomic transaction and mark previous latest as not-latest
    try:
        with transaction.atomic():
            new.save()               # this will recompute hashes (model.save does recompute)
            new.mark_as_latest()     # will update previous latest row(s)
    except Exception as e:
        # log or show error
        try:
            logger.exception("Failed creating new resume version: %s", e)
        except Exception:
            pass
        messages.error(request, f"Failed to create new version: {e}")
        return redirect("my_resume")

    messages.success(request, f"Created new resume version v{new.version}")
    return redirect("view_resume", resume_id=new.id)


# LIST RESUMES (latest per group + groups mapping)
from django.db import DatabaseError
import traceback

# def my_resume(request):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         messages.error(request, "Please login first.")
#         return redirect("jobseeker_login")

#     # Resolve owner (Django user) safely via ORM only
#     owner = None
#     try:
#         owner = UserModel.objects.get(pk=user_id)
#     except UserModel.DoesNotExist:
#         try:
#             owner = UserModel.objects.get(user_id=user_id)
#         except UserModel.DoesNotExist:
#             owner = None
#         except Exception:
#             logger.exception("User lookup by user_id failed for %s", user_id)
#             owner = None
#     except Exception:
#         logger.exception("User lookup by pk failed for %s", user_id)
#         owner = None

#     if not owner:
#         messages.error(request, "User not found.")
#         return render(request, "my_resume.html", {"latest_resumes": [], "resume_groups": {}})

#     try:
#         # Fetch all resumes for owner using ORM (no ORDER BY at DB level)
#         owner_resumes_qs = Resume.objects.filter(owner_id=owner.pk)
#         owner_resumes = list(owner_resumes_qs)  # evaluate queryset (unsorted)

#         # Sort in Python by updated_at (newest first)
#         owner_resumes_sorted = sorted(owner_resumes, key=lambda r: getattr(r, "updated_at", None) or 0, reverse=True)

#         # latest_resumes: those marked is_latest (preserve sorted order)
#         latest_resumes = [r for r in owner_resumes_sorted if getattr(r, "is_latest", False)]

#         # Build resume_groups (version history) grouped by group_id and versions newest-first
#         all_resumes_sorted = sorted(owner_resumes, key=lambda r: (str(getattr(r, "group_id", "")), -int(getattr(r, "version", 0) or 0)))
#         resume_groups = {}
#         for r in all_resumes_sorted:
#             gid = str(getattr(r, "group_id", ""))
#             resume_groups.setdefault(gid, []).append(r)

#         # Check blockchain connectivity (best-effort)
#         try:
#             connected = bool(is_connected())
#         except Exception:
#             connected = False

#         # Attach safe tx info to each latest resume (best-effort RPC enrich)
#         for resume in latest_resumes:
#             tx = getattr(resume, "tx_hash", None) or getattr(resume, "blockchain_tx", None)
#             resume.tx_hash_safe = str(tx) if tx is not None else None
#             resume.tx_details = None
#             if resume.tx_hash_safe and connected:
#                 try:
#                     th = resume.tx_hash_safe
#                     if not str(th).startswith("0x"):
#                         th = "0x" + str(th)
#                     txobj = web3.eth.get_transaction(th)
#                     # unify access whether dict-like or attr-like
#                     resume.tx_details = {
#                         "from_address": txobj.get("from") if isinstance(txobj, dict) else getattr(txobj, "from", None),
#                         "to_address": txobj.get("to") if isinstance(txobj, dict) else getattr(txobj, "to", None),
#                         "gas": txobj.get("gas") if isinstance(txobj, dict) else getattr(txobj, "gas", None),
#                         "nonce": txobj.get("nonce") if isinstance(txobj, dict) else getattr(txobj, "nonce", None),
#                         "block": txobj.get("blockNumber") if isinstance(txobj, dict) else getattr(txobj, "blockNumber", None),
#                     }
#                 except Exception:
#                     # keep tx_details None on any RPC failure
#                     resume.tx_details = None

#         return render(request, "my_resume.html", {
#             "latest_resumes": latest_resumes,
#             "resume_groups": resume_groups,
#         })

#     except Exception as exc:
#         logger.exception("my_resume ORM path failed: %s", exc)
#         # graceful fallback: return empty lists so UI doesn't break
#         messages.error(request, "Could not load resumes. See server logs.")
#         return render(request, "my_resume.html", {"latest_resumes": [], "resume_groups": {}})
def my_resume(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    # -------------------------------------------------
    # Resume type toggle (created / uploaded)
    # -------------------------------------------------
    resume_type = request.GET.get("type", "created")

    # -------------------------------------------------
    # Resolve owner (Django user) safely via ORM only
    # -------------------------------------------------
    owner = None
    try:
        owner = UserModel.objects.get(pk=user_id)
    except UserModel.DoesNotExist:
        try:
            owner = UserModel.objects.get(user_id=user_id)
        except UserModel.DoesNotExist:
            owner = None
        except Exception:
            logger.exception("User lookup by user_id failed for %s", user_id)
            owner = None
    except Exception:
        logger.exception("User lookup by pk failed for %s", user_id)
        owner = None

    if not owner:
        messages.error(request, "User not found.")
        return render(request, "my_resume.html", {
            "resume_type": resume_type,
            "latest_resumes": [],
            "uploaded_resumes": [],
            "resume_groups": {},
        })

    try:
        # =================================================
        # CREATED RESUMES (EXISTING LOGIC — UNCHANGED)
        # =================================================

        # Fetch all resumes for owner using ORM (no ORDER BY at DB level)
        owner_resumes_qs = Resume.objects.filter(owner_id=owner.pk)
        owner_resumes = list(owner_resumes_qs)  # evaluate queryset (unsorted)

        # Sort in Python by updated_at (newest first)
        owner_resumes_sorted = sorted(
            owner_resumes,
            key=lambda r: getattr(r, "updated_at", None) or 0,
            reverse=True
        )

        # latest_resumes: those marked is_latest (preserve sorted order)
        latest_resumes = [
            r for r in owner_resumes_sorted
            if getattr(r, "is_latest", False)
        ]

        # Build resume_groups (version history)
        all_resumes_sorted = sorted(
            owner_resumes,
            key=lambda r: (
                str(getattr(r, "group_id", "")),
                -int(getattr(r, "version", 0) or 0)
            )
        )

        resume_groups = {}
        for r in all_resumes_sorted:
            gid = str(getattr(r, "group_id", ""))
            resume_groups.setdefault(gid, []).append(r)

        # -------------------------------------------------
        # Blockchain connectivity (best-effort)
        # -------------------------------------------------
        try:
            connected = bool(is_connected())
        except Exception:
            connected = False

        # -------------------------------------------------
        # Attach safe tx info to each latest resume
        # -------------------------------------------------
        for resume in latest_resumes:
            tx = getattr(resume, "tx_hash", None) or getattr(resume, "blockchain_tx", None)
            resume.tx_hash_safe = str(tx) if tx is not None else None
            resume.tx_details = None

            if resume.tx_hash_safe and connected:
                try:
                    th = resume.tx_hash_safe
                    if not str(th).startswith("0x"):
                        th = "0x" + str(th)

                    txobj = web3.eth.get_transaction(th)

                    resume.tx_details = {
                        "from_address": txobj.get("from") if isinstance(txobj, dict) else getattr(txobj, "from", None),
                        "to_address": txobj.get("to") if isinstance(txobj, dict) else getattr(txobj, "to", None),
                        "gas": txobj.get("gas") if isinstance(txobj, dict) else getattr(txobj, "gas", None),
                        "nonce": txobj.get("nonce") if isinstance(txobj, dict) else getattr(txobj, "nonce", None),
                        "block": txobj.get("blockNumber") if isinstance(txobj, dict) else getattr(txobj, "blockNumber", None),
                    }
                except Exception:
                    resume.tx_details = None

        # =================================================
        # UPLOADED RESUMES (NEW — SAFE ADDITION)
        # =================================================
        uploaded_resumes = []
        try:
            from userapp.models import UploadedResume
            uploaded_resumes = list(
                UploadedResume.objects
                .filter(user_id=owner.pk)
                .order_by("-uploaded_at")
            )
        except Exception:
            logger.exception("Failed to load uploaded resumes for user %s", owner.pk)
            uploaded_resumes = []

        # =================================================
        # FINAL RENDER
        # =================================================
        return render(request, "my_resume.html", {
            "resume_type": resume_type,
            "latest_resumes": latest_resumes,
            "uploaded_resumes": uploaded_resumes,
            "resume_groups": resume_groups,
        })

    except Exception as exc:
        logger.exception("my_resume ORM path failed: %s", exc)
        messages.error(request, "Could not load resumes. See server logs.")

        return render(request, "my_resume.html", {
            "resume_type": resume_type,
            "latest_resumes": [],
            "uploaded_resumes": [],
            "resume_groups": {},
        })
# userapp/views.py

# EDIT RESUME (create new version in same group)
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
import json

def edit_resume(request, resume_id):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    resume = get_object_or_404(
        Resume,
        id=resume_id,
        owner_id=user_id
    )

    if request.method == "POST":

        # ---------- BASIC ----------
        resume.fullName = request.POST.get("fullName", resume.fullName)
        resume.title = request.POST.get("title", resume.title)
        resume.email = request.POST.get("email", resume.email)
        resume.phone = request.POST.get("phone", resume.phone)
        resume.location = request.POST.get("location", resume.location)
        resume.summary = request.POST.get("summary", resume.summary)
        resume.linkedin = request.POST.get("linkedin", resume.linkedin)
        resume.github = request.POST.get("github", resume.github)

        # ---------- JSON ----------
        resume.education = safe_load(request.POST.get("education_json"), default=resume.education)
        resume.experience = safe_load(request.POST.get("experience_json"), default=resume.experience)
        resume.projects = safe_load(request.POST.get("projects_json"), default=resume.projects)
        resume.skills = safe_load(request.POST.get("skills_json"), default=resume.skills)
        resume.languages = safe_load(request.POST.get("languages_json"), default=resume.languages)
        resume.certifications = safe_load(request.POST.get("certifications_json"), default=resume.certifications)
        resume.achievements = safe_load(request.POST.get("achievements_json"), default=resume.achievements)

        # ---------- HASH + SAVE ----------
        resume.recompute_hashes()
        resume.save()

        # ---------- BLOCKCHAIN ----------
        try:
            if is_connected():
                record_anchor_for_resume(resume, resume.owner_id)
        except Exception:
            logger.exception("Blockchain anchoring failed on edit")

        messages.success(request, "Resume updated successfully.")
        return redirect("my_resume")

    # ✅ THIS IS WHAT WAS MISSING
    resume_json = {
        "education": resume.education or [],
        "experience": resume.experience or [],
        "projects": resume.projects or [],
        "skills": resume.skills or [],
        "certifications": resume.certifications or [],
        "achievements": resume.achievements or [],
        "languages": resume.languages or [],
    }

    return render(request, "create_resume.html", {
        "resume": resume,
        "resume_json": resume_json,
        "edit_mode": True
    })


# VIEW RESUME
def view_resume(request, resume_id):
    resume = get_object_or_404(Resume, id=resume_id)

    for field in ["education", "experience", "projects", "skills", "languages", "certifications", "achievements"]:
        value = getattr(resume, field, None)
        try:
            if isinstance(value, str):
                parsed = json.loads(value)
                setattr(resume, field, parsed)
            else:
                setattr(resume, field, value if value is not None else [])
        except Exception:
            setattr(resume, field, [])

    return render(request, "view_resume.html", {"resume": resume})

# VERIFY RESUME (updated to prefer local anchor history)
def verify_resume(request, resume_id):
    """
    Show verification details for the SPECIFIC resume identified by resume_id.
    This version:
      - Operates on the given Resume instance only (no "latest across user" magic).
      - Uses anchor records attached to that resume (all anchors) and exposes them to the template.
      - Builds a tx_details dict with predictable keys for template use.
    """
    resume = get_object_or_404(Resume, id=resume_id)

    def _safe_get(obj, key, alt=None):
        try:
            if obj is None:
                return alt
            if isinstance(obj, dict):
                return obj.get(key, alt)
            if hasattr(obj, "get"):
                try:
                    return obj.get(key, alt)
                except Exception:
                    pass
            return getattr(obj, key, alt)
        except Exception:
            return alt

    tx_details = None
    anchors_list = []

    # collect anchor history for this resume (all anchors)
    try:
        anchors_qs = resume.anchors.order_by("-created_at").all()
        for a in anchors_qs:
            anchors_list.append({
                "tx_hash": a.tx_hash,
                "onchain_hash": a.onchain_hash,
                "block_number": a.block_number,
                "block_timestamp": a.block_timestamp,
                "receipt": a.receipt,
                "created_at": a.created_at,
            })
    except Exception:
        anchors_list = []

    # Primary strategy: if there is at least one anchor for this resume, prefer the most recent anchor *for this resume*
    chosen_anchor = None
    try:
        chosen_anchor = resume.anchors.order_by("-created_at").first()
    except Exception:
        chosen_anchor = None

    try:
        # If we have an anchor for this resume, populate tx_details from the anchor->receipt first
        if chosen_anchor:
            tx_hash_safe = chosen_anchor.tx_hash
            tx_details = {
                "tx_hash": tx_hash_safe,
                "block": chosen_anchor.block_number,
                "receipt": chosen_anchor.receipt,
                "block_timestamp": chosen_anchor.block_timestamp,
                "from_address": None,
                "to_address": None,
                "gas": None,
                "gas_used": None,
                "nonce": None,
                "raw": None,
            }

            # Normalize receipt if it's a string
            rec = chosen_anchor.receipt
            if isinstance(rec, str):
                try:
                    rec = json.loads(rec)
                except Exception:
                    # keep as-is if not JSON
                    rec = None

            # Pull values out of receipt (receipt often contains from/to and gasUsed)
            if isinstance(rec, dict):
                tx_details["from_address"] = rec.get("from") or rec.get("sender") or tx_details["from_address"]
                tx_details["to_address"] = rec.get("to") or rec.get("receiver") or tx_details["to_address"]
                gu = rec.get("gasUsed") or rec.get("cumulativeGasUsed")
                if gu is not None:
                    try:
                        tx_details["gas_used"] = int(gu)
                    except Exception:
                        tx_details["gas_used"] = gu

                # ensure block normalized
                if tx_details["block"] is None:
                    bn = rec.get("blockNumber")
                    if isinstance(bn, str) and bn.startswith("0x"):
                        try:
                            tx_details["block"] = int(bn, 16)
                        except Exception:
                            pass
                    else:
                        try:
                            tx_details["block"] = int(bn) if bn is not None else tx_details["block"]
                        except Exception:
                            pass

            # If RPC available try to fetch the transaction for gas limit and nonce
            if tx_hash_safe and callable(is_connected) and is_connected():
                try:
                    th = tx_hash_safe if str(tx_hash_safe).startswith("0x") else "0x" + str(tx_hash_safe)
                    txobj = web3.eth.get_transaction(th)
                    if txobj:
                        # unify access whether dict-like or attr-like
                        tx_from = txobj.get("from") if isinstance(txobj, dict) else getattr(txobj, "from", None)
                        tx_to   = txobj.get("to")   if isinstance(txobj, dict) else getattr(txobj, "to", None)
                        tx_gas  = txobj.get("gas")  if isinstance(txobj, dict) else getattr(txobj, "gas", None)
                        tx_nonce = txobj.get("nonce") if isinstance(txobj, dict) else getattr(txobj, "nonce", None)

                        if tx_from:
                            tx_details["from_address"] = tx_from
                        if tx_to:
                            tx_details["to_address"] = tx_to
                        if tx_gas is not None:
                            try:
                                tx_details["gas"] = int(tx_gas)
                            except Exception:
                                tx_details["gas"] = tx_gas
                        if tx_nonce is not None:
                            try:
                                tx_details["nonce"] = int(tx_nonce)
                            except Exception:
                                tx_details["nonce"] = tx_nonce

                        tx_details["raw"] = txobj
                except Exception:
                    logger.debug("RPC get_transaction failed for %s", tx_hash_safe, exc_info=True)

            # If some keys still missing, fall back to saved fields on resume
            if not tx_details.get("from_address"):
                tx_details["from_address"] = getattr(resume, "from_address", None)
            if not tx_details.get("to_address"):
                tx_details["to_address"] = getattr(resume, "to_address", None)
            if tx_details.get("gas") is None:
                tx_details["gas"] = getattr(resume, "gas_limit", None)
            if tx_details.get("gas_used") is None:
                tx_details["gas_used"] = getattr(resume, "gas_used", None)
            if tx_details.get("nonce") is None:
                tx_details["nonce"] = getattr(resume, "nonce", None)
            if tx_details.get("block_timestamp") is None:
                tx_details["block_timestamp"] = getattr(resume, "block_timestamp", None)

        else:
            # No anchor exists for this specific resume - try to build tx_details from resume stored fields
            tx_hash_safe = getattr(resume, "tx_hash", None) or getattr(resume, "blockchain_tx", None)
            if tx_hash_safe and isinstance(tx_hash_safe, str) and not tx_hash_safe.startswith("0x"):
                tx_hash_safe = "0x" + tx_hash_safe

            tx_details = {
                "tx_hash": tx_hash_safe,
                "block": getattr(resume, "block_number", None),
                "receipt": getattr(resume, "tx_receipt", None),
                "block_timestamp": getattr(resume, "block_timestamp", None),
                "from_address": getattr(resume, "from_address", None),
                "to_address": getattr(resume, "to_address", None),
                "gas": getattr(resume, "gas_limit", None),
                "gas_used": getattr(resume, "gas_used", None),
                "nonce": getattr(resume, "nonce", None),
                "raw": None
            }

            # If RPC is available, try to enrich tx details
            if tx_hash_safe and callable(is_connected) and is_connected():
                try:
                    th = tx_hash_safe if str(tx_hash_safe).startswith("0x") else "0x" + str(tx_hash_safe)
                    txobj = web3.eth.get_transaction(th)
                    if txobj:
                        tx_details["raw"] = txobj
                        tx_from = txobj.get("from") if isinstance(txobj, dict) else getattr(txobj, "from", None)
                        tx_to   = txobj.get("to") if isinstance(txobj, dict) else getattr(txobj, "to", None)
                        tx_gas  = txobj.get("gas") if isinstance(txobj, dict) else getattr(txobj, "gas", None)
                        tx_nonce = txobj.get("nonce") if isinstance(txobj, dict) else getattr(txobj, "nonce", None)
                        if tx_from: tx_details["from_address"] = tx_from
                        if tx_to: tx_details["to_address"] = tx_to
                        if tx_gas is not None:
                            try: tx_details["gas"] = int(tx_gas)
                            except Exception: tx_details["gas"] = tx_gas
                        if tx_nonce is not None:
                            try: tx_details["nonce"] = int(tx_nonce)
                            except Exception: tx_details["nonce"] = tx_nonce
                except Exception:
                    logger.debug("RPC get_transaction failed for %s", tx_hash_safe, exc_info=True)

    except Exception as e:
        logger.exception("Unexpected error while preparing tx_details for resume %s: %s", resume_id, e)
        tx_details = None

    # local verification (per-field mismatches + recomputed overall hash)
    try:
        local_check = resume.verify_local() if hasattr(resume, "verify_local") else None
    except Exception:
        local_check = {
            "recomputed_resume_hash": None,
            "stored_resume_hash": getattr(resume, "resume_hash", None),
            "local_hash": getattr(resume, "local_hash", None),
            "field_mismatches": {},
            "resume_match": False,
            "local_match": False,
        }
        logger.exception("verify_local() failed for resume %s", resume_id)

    # Determine tampered / verified flags using stored hashes and onchain hash (keep your existing logic)
    try:
        recomputed_hash = (local_check.get("recomputed_resume_hash") if local_check else None) or ""
        recomputed_hash = str(recomputed_hash).lower()
        stored_hash = str(getattr(resume, "resume_hash", "") or "").lower()

        # prefer anchor onchain hash for this resume
        anchor_onchain = None
        try:
            anchor_obj = resume.anchors.order_by("-created_at").first()
            if anchor_obj:
                anchor_onchain = anchor_obj.onchain_hash
        except Exception:
            anchor_onchain = None

        onchain_hash = (anchor_onchain or getattr(resume, "onchain_hash", None) or "").lower()

        tampered = False
        if recomputed_hash and stored_hash and recomputed_hash != stored_hash:
            tampered = True
        if onchain_hash and stored_hash and onchain_hash != stored_hash:
            tampered = True

        verified = False
        if (recomputed_hash and stored_hash and onchain_hash) and (recomputed_hash == stored_hash == onchain_hash):
            verified = True
            tampered = False
    except Exception:
        logger.exception("Error computing verification flags for resume %s", resume_id)
        tampered = False
        verified = False

    # Prepare anchors_list already built above
    context = {
        "resume": resume,
        "tx_details": tx_details,
        "local_check": local_check,
        "local_hash": (local_check.get("recomputed_resume_hash") if local_check else None) or "—",
        "stored_hash": getattr(resume, "resume_hash", "—") or "—",
        "onchain_hash": (onchain_hash if 'onchain_hash' in locals() else (getattr(resume, "onchain_hash", None) or "—")) or "—",
        "tx_hash": tx_details.get("tx_hash") if tx_details else (getattr(resume, "tx_hash", None) or getattr(resume, "blockchain_tx", None)),
        "block_number": getattr(resume, "block_number", None),
        "timestamp": getattr(resume, "block_timestamp", None),
        "tampered": tampered,
        "verified": verified,
        "anchors": anchors_list,
    }

    return render(request, "verify_resume.html", context)


from django.shortcuts import get_object_or_404, render
import logging

logger = logging.getLogger(__name__)

def blockchain_status(request, resume_id):
    """
    Show blockchain status for a resume:
     - fetch tx + receipt + block info when RPC is available
     - tolerate missing tx or RPC and render friendly info
    Template: 'blockchain_status.html' (expects 'resume' and 'tx_details')
    """
    resume = get_object_or_404(Resume, id=resume_id)

    # prefer new field tx_hash, fall back to legacy blockchain_tx
    tx_hash = getattr(resume, "tx_hash", None) or getattr(resume, "blockchain_tx", None)
    if isinstance(tx_hash, str) and tx_hash and not tx_hash.startswith("0x"):
        tx_hash = "0x" + tx_hash

    tx_details = None
    receipt = None
    block = None
    block_timestamp = None

    try:
        if tx_hash and callable(is_connected) and is_connected():
            try:
                tx = web3.eth.get_transaction(tx_hash)
                try:
                    receipt = web3.eth.get_transaction_receipt(tx_hash)
                except Exception:
                    receipt = None

                # block info (if receipt has blockNumber)
                block_number = None
                if receipt:
                    block_number = getattr(receipt, "blockNumber", None) or (receipt.get("blockNumber") if isinstance(receipt, dict) else None)
                elif tx:
                    block_number = getattr(tx, "blockNumber", None) or (tx.get("blockNumber") if isinstance(tx, dict) else None)

                if block_number is not None:
                    try:
                        block = web3.eth.get_block(block_number)
                    except Exception:
                        block = None

                # derive timestamp
                if block:
                    ts = getattr(block, "timestamp", None) or (block.get("timestamp") if isinstance(block, dict) else None)
                    if ts is not None:
                        try:
                            # keep timezone-aware as in your project
                            from django.utils import timezone
                            block_timestamp = timezone.make_aware(datetime.fromtimestamp(int(ts)))
                        except Exception:
                            block_timestamp = ts

                # build tx_details dictionary for template
                tx_details = {
                    "tx_hash": tx_hash,
                    "from": (tx.get("from") if isinstance(tx, dict) else getattr(tx, "from", None)) if tx else None,
                    "to": (tx.get("to") if isinstance(tx, dict) else getattr(tx, "to", None)) if tx else None,
                    "gas": (tx.get("gas") if isinstance(tx, dict) else getattr(tx, "gas", None)) if tx else None,
                    "nonce": (tx.get("nonce") if isinstance(tx, dict) else getattr(tx, "nonce", None)) if tx else None,
                    "receipt": dict(receipt) if receipt and not isinstance(receipt, dict) else (receipt if receipt else None),
                    "block_number": block_number,
                    "block_hash": (getattr(block, "hash", None).hex() if block and hasattr(getattr(block, "hash", None), "hex") else (block.get("hash") if isinstance(block, dict) else None)),
                    "block_timestamp": block_timestamp,
                }
            except Exception as ex_tx:
                logger.exception("Failed to fetch tx/receipt for resume %s tx=%s: %s", resume_id, tx_hash, ex_tx)
                tx_details = None
        else:
            # RPC not reachable or no tx known
            tx_details = None
    except Exception as ex:
        logger.exception("Error in blockchain_status for resume %s: %s", resume_id, ex)
        tx_details = None

    # fallback: include stored DB metadata so template can show something
    context = {
        "resume": resume,
        "tx_details": tx_details,
        "tx_hash_stored": tx_hash or getattr(resume, "blockchain_tx", None),
        "onchain_hash": getattr(resume, "onchain_hash", None),
        "stored_block_number": getattr(resume, "block_number", None),
        "stored_block_timestamp": getattr(resume, "block_timestamp", None),
    }

    return render(request, "blockchain_status.html", context)

# ---------------- JOB BROWSING / APPLY / APPLICATIONS ----------------
from django.db.models import Q

def browse_jobs(request):
    query = request.GET.get("q", "")

    # Fetch jobs without ORDER BY (Djongo cannot translate ORDER BY)
    try:
        base_qs = LocalJobPosting.objects.filter(is_active=1)
        jobs_list = list(base_qs)  # evaluate ORM queryset safely

        # Sort in Python by posted_at DESC (newest first)
        jobs_list = sorted(
            jobs_list,
            key=lambda j: getattr(j, "posted_at", None) or 0,
            reverse=True
        )
    except Exception as e:
        logger.exception("browse_jobs: failed to load jobs: %s", e)
        jobs_list = []

    # Apply search filtering in Python (safe, avoids Djongo SQL problems)
    if query:
        q_lower = query.lower()
        filtered = []
        for job in jobs_list:
            try:
                title = (job.title or "").lower()
                desc = (job.description or "").lower()
                skills = (job.skills_required or "").lower()
                location = (job.location or "").lower()
                company = ((job.employer.company_name) if job.employer else "").lower()

                if (
                    q_lower in title or
                    q_lower in desc or
                    q_lower in skills or
                    q_lower in location or
                    q_lower in company
                ):
                    filtered.append(job)
            except Exception:
                continue
        jobs_list = filtered

    return render(request, "browse_jobs.html", {"jobs": jobs_list, "query": query})


# apply_job (atomic resume save -> application)
# keep MAX_UPLOAD_BYTES, ALLOWED_EXT, WKHTMLTOPDF_PATH as earlier in your file
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXT = {".pdf", ".doc", ".docx"}
WKHTMLTOPDF_PATH = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"
PDF_DEBUG_PATH = r"C:\temp\resume_debug_application.html"

def load_json(value):
    try:
        return json.loads(value) if value else []
    except:
        return []

def generate_pdf_bytes_from_template(request, resume_obj):
    json_fields = ["education", "experience", "skills", "projects", "languages", "certifications", "achievements"]
    resume_data = {}
    scalar_fields = ["fullName", "name", "user_name", "email", "user_contact", "phone", "user_age", "Location", "address", "linkedin", "github", "summary", "title", "headline"]
    for f in scalar_fields:
        val = getattr(resume_obj, f, None)
        if val is None:
            val = getattr(resume_obj, f.lower(), "") if isinstance(f, str) else ""
        resume_data[f] = val if val is not None else ""
    for jf in json_fields:
        raw = getattr(resume_obj, jf, None)
        resume_data[jf] = load_json(raw)
    resume_for_template = SimpleNamespace(**resume_data)
    html = render_to_string("resume_pdf.html", {"resume": resume_for_template, "user": getattr(resume_obj, "owner", None), "request": request})
    wk_path = WKHTMLTOPDF_PATH
    config = pdfkit.configuration(wkhtmltopdf=wk_path) if os.path.exists(wk_path) else None
    options = {"page-size": "A4", "encoding": "UTF-8", "margin-top": "12mm", "margin-bottom": "12mm", "margin-left": "10mm", "margin-right": "10mm", "enable-local-file-access": ""}
    pdf_bytes = pdfkit.from_string(html, False, options=options, configuration=config)
    return pdf_bytes


from urllib.parse import unquote

from django.http import FileResponse, Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_exempt

from django.core.files.storage import default_storage
import os


import os
from urllib.parse import unquote

from django.http import FileResponse, Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_exempt
from django.core.files.storage import default_storage

from userapp.models import JobApplication


@xframe_options_exempt
def resume_iframe_by_path(request, resume_path):
    if not resume_path:
        raise Http404("Invalid resume path")

    resume_path = unquote(resume_path)

    # ---------- AUTH ----------
    session_user_id = request.session.get("user_id")
    if not session_user_id:
        return HttpResponseForbidden("Not authenticated")

    # ---------- FIND APPLICATION (SQL) ----------
    try:
        app = JobApplication.objects.filter(
            uploaded_resume_file=resume_path
        ).select_related("user").first()
    except Exception:
        app = None

    if not app:
        raise Http404("Application / resume not found")

    # ---------- OWNERSHIP CHECK ----------
    if str(app.user_id) != str(session_user_id):
        return HttpResponseForbidden("Not allowed to view this resume")

    # ---------- FILE EXISTS ----------
    if not default_storage.exists(resume_path):
        raise Http404("Resume file not found on server")

    try:
        fh = default_storage.open(resume_path, "rb")
    except Exception:
        raise Http404("Could not open resume file")

    filename = os.path.basename(resume_path)

    response = FileResponse(fh, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


import os
import json
import logging
from datetime import datetime
from types import SimpleNamespace
from urllib.parse import unquote

from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, FileResponse, Http404, HttpResponseForbidden
from django.contrib import messages
from django.utils import timezone
from django.utils.text import get_valid_filename
from django.template.loader import render_to_string
from django.views.decorators.clickjacking import xframe_options_exempt
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

import pdfkit
from bson import ObjectId

from mainapp.models import UserModel
from userapp.models import Resume
from employerapp.models import JobPosting


logger = logging.getLogger(__name__)

# ---------------- CONSTANTS ----------------
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXT = {".pdf", ".doc", ".docx"}
WKHTMLTOPDF_PATH = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"

# ---------------- HELPERS ----------------
def resolve_session_user(session_user_id):
    if not session_user_id:
        return None
    try:
        return UserModel.objects.get(pk=session_user_id)
    except Exception:
        try:
            return UserModel.objects.get(user_id=session_user_id)
        except Exception:
            return None

def load_json(value):
    try:
        return json.loads(value) if isinstance(value, str) else value
    except Exception:
        return []

# ---------------- APPLY JOB (MONGODB) ----------------
# from django.shortcuts import render, redirect, get_object_or_404
# from django.contrib import messages
# from django.utils import timezone
# from django.core.files.storage import default_storage
# from django.core.files.base import ContentFile
# from django.utils.text import get_valid_filename
# import os

# from employerapp.models import JobPosting
# from userapp.models import Resume, JobApplication
# from mainapp.models import UserModel

# MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB
# ALLOWED_EXT = {".pdf", ".doc", ".docx"}


# def apply_job(request, job_id):

#     # ---------- SESSION ----------
#     user_id = request.session.get("user_id")
#     if not user_id:
#         messages.error(request, "Please login again.")
#         return redirect("jobseeker_login")

#     user = get_object_or_404(UserModel, pk=user_id)

#     # ---------- JOB ----------
#     job = get_object_or_404(JobPosting, pk=job_id)

#     # ---------- DUPLICATE CHECK ----------
#     if JobApplication.objects.filter(user=user, job=job).exists():
#         messages.warning(request, "You already applied for this job.")
#         return redirect("my_applications")

#     # ---------- GET ----------
#     if request.method == "GET":
#         resumes = Resume.objects.filter(owner=user, is_latest=True)
#         return render(
#             request,
#             "apply_job.html",
#             {
#                 "job": job,
#                 "resumes": resumes,
#                 "user": user,
#             }
#         )

#     # ============================
#     # POST STARTS HERE
#     # ============================

#     resume_option = request.POST.get("resume_option")

#     selected_resume_id = None
#     uploaded_file = None

#     if resume_option == "existing":
#         selected_resume_id = request.POST.get("selected_resume_id")

#     elif resume_option == "upload":
#         uploaded_file = request.FILES.get("resume")

#     resume_obj = None
#     uploaded_resume_file = None

#     # ---------- EXISTING RESUME ----------
#     if selected_resume_id:
#         resume_obj = Resume.objects.filter(
#             pk=selected_resume_id,
#             owner=user
#         ).first()

#         if not resume_obj:
#             messages.error(request, "Selected resume not found.")
#             return redirect("apply_job", job_id=job_id)

#         uploaded_resume_file = resume_obj.file

#     # ---------- FILE UPLOAD ----------
#     if uploaded_file:
#         if uploaded_file.size > MAX_UPLOAD_BYTES:
#             messages.error(request, "Resume file too large.")
#             return redirect("apply_job", job_id=job_id)

#         filename = get_valid_filename(uploaded_file.name)
#         ext = os.path.splitext(filename)[1].lower()

#         if ext not in ALLOWED_EXT:
#             messages.error(request, "Unsupported file type.")
#             return redirect("apply_job", job_id=job_id)

#         # mark previous resumes not latest (optional but recommended)
#         Resume.objects.filter(owner=user).update(is_latest=False)

#         # ---------- CREATE Resume OBJECT ----------
#         resume_obj = Resume.objects.create(
#             owner=user,
#             fullName=user.user_name,
#             email=user.user_email,
#             phone=user.user_contact,
#             is_latest=True,
#         )

#         # ---------- SAVE FILE INTO Resume ----------
#         resume_obj.file.save(
#             f"{uuid.uuid4()}{ext}",
#             uploaded_file,
#             save=True
#         )

#         uploaded_resume_file = resume_obj.file

#     # ---------- CREATE APPLICATION ----------
#     JobApplication.objects.create(
#         user=user,
#         job=job,
#         full_name=resume_obj.fullName if resume_obj else user.user_name,
#         email=resume_obj.email if resume_obj else user.user_email,
#         phone=resume_obj.phone if resume_obj else user.user_contact,
#         age=user.user_age,
#         resume=uploaded_resume_file,   # ✅ FileField
#         resume_obj=resume_obj,          # ✅ FK
#         status="Pending",
#     )

#     messages.success(request, "Application submitted successfully!")
#     return redirect("my_applications")
# ---------------- APPLY JOB ----------------
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils.text import get_valid_filename
import os, uuid

from employerapp.models import JobPosting
from userapp.models import Resume, UploadedResume, JobApplication
from mainapp.models import UserModel

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB
ALLOWED_EXT = {".pdf", ".doc", ".docx"}


def apply_job(request, job_id):

    # ---------- SESSION ----------
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login again.")
        return redirect("jobseeker_login")

    user = get_object_or_404(UserModel, pk=user_id)

    # ---------- JOB ----------
    job = get_object_or_404(JobPosting, pk=job_id)

    # ---------- DUPLICATE CHECK ----------
    if JobApplication.objects.filter(user=user, job=job).exists():
        messages.warning(request, "You already applied for this job.")
        return redirect("my_applications")

    # =====================================================
    # GET → SHOW APPLY FORM
    # =====================================================
    if request.method == "GET":
        created_resumes = Resume.objects.filter(
            owner=user,
            is_latest=True
        )

        uploaded_resumes = UploadedResume.objects.filter(
            user=user,
            is_active=True,
            is_anchored=True
        )

        return render(
            request,
            "apply_job.html",
            {
                "job": job,
                "created_resumes": created_resumes,
                "uploaded_resumes": uploaded_resumes,
                "user": user,
            }
        )

    # =====================================================
    # POST → APPLY
    # =====================================================

    resume_option = request.POST.get("resume_option")

    resume_obj = None
    uploaded_resume = None
    uploaded_file = None

    # -----------------------------------------------------
    # OPTION 1: CREATED RESUME
    # -----------------------------------------------------
    if resume_option == "existing":
        selected_resume_id = request.POST.get("selected_resume_id")

        resume_obj = Resume.objects.filter(
            pk=selected_resume_id,
            owner=user,
            is_latest=True
        ).first()

        if not resume_obj:
            messages.error(request, "Selected resume not found.")
            return redirect("apply_job", job_id=job_id)

    # -----------------------------------------------------
    # OPTION 2: UPLOADED (BLOCKCHAIN) RESUME
    # -----------------------------------------------------
    elif resume_option == "uploaded":
        uploaded_resume_id = request.POST.get("uploaded_resume_id")

        uploaded_resume = UploadedResume.objects.filter(
            pk=uploaded_resume_id,
            user=user,
            is_anchored=True,
            is_active=True
        ).first()

        if not uploaded_resume:
            messages.error(request, "Uploaded resume not found or not verified.")
            return redirect("apply_job", job_id=job_id)

    # -----------------------------------------------------
    # OPTION 3: UPLOAD NEW FILE
    # -----------------------------------------------------
    elif resume_option == "upload":
        uploaded_file = request.FILES.get("resume")

        if not uploaded_file:
            messages.error(request, "Please upload a resume file.")
            return redirect("apply_job", job_id=job_id)

        if uploaded_file.size > MAX_UPLOAD_BYTES:
            messages.error(request, "Resume file too large (max 5MB).")
            return redirect("apply_job", job_id=job_id)

        filename = get_valid_filename(uploaded_file.name)
        ext = os.path.splitext(filename)[1].lower()

        if ext not in ALLOWED_EXT:
            messages.error(request, "Unsupported file type.")
            return redirect("apply_job", job_id=job_id)

        # mark previous resumes not latest
        Resume.objects.filter(owner=user).update(is_latest=False)

        resume_obj = Resume.objects.create(
            owner=user,
            fullName=user.user_name,
            email=user.user_email,
            phone=user.user_contact,
            is_latest=True,
        )

        resume_obj.file.save(
            f"{uuid.uuid4()}{ext}",
            uploaded_file,
            save=True
        )

    else:
        messages.error(request, "Invalid resume selection.")
        return redirect("apply_job", job_id=job_id)

    # -----------------------------------------------------
    # CREATE JOB APPLICATION (SNAPSHOT HAPPENS IN MODEL)
    # -----------------------------------------------------
    JobApplication.objects.create(
        user=user,
        job=job,

        full_name=user.user_name,
        email=user.user_email,
        phone=user.user_contact,
        age=user.user_age,

        resume=resume_obj.file if resume_obj else None,
        resume_obj=resume_obj,
        uploaded_resume=uploaded_resume,

        status="Pending",
    )

    messages.success(request, "Application submitted successfully!")
    return redirect("my_applications")

import uuid

# ---------------- MY APPLICATIONS ----------------
def my_applications(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    try:
        user = UserModel.objects.get(pk=user_id)
    except UserModel.DoesNotExist:
        messages.error(request, "User not found. Please login again.")
        return redirect("jobseeker_login")

    # 🔥 CLEAR OLD SESSION MESSAGES HERE
    list(messages.get_messages(request))

    applications = (
        JobApplication.objects
        .filter(user=user)
        .select_related(
            "job",
            "verification_response",
               "readiness_assessment"   # ✅ THIS IS THE KEY LINE
        )
        .order_by("-applied_at")
    )

    return render(
        request,
        "my_applications.html",
        {
            "applications": applications
        }
    )
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponseForbidden

from employerapp.models import VerificationResponse
from userapp.models import JobApplication


def submit_verification(request, app_id):
    if request.method != "POST":
        return HttpResponseForbidden("Invalid request")

    # ✅ custom login check
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    application = get_object_or_404(
        JobApplication,
        pk=app_id,
        user_id=user_id      # 🔐 ownership check
    )

    vr = get_object_or_404(
        VerificationResponse,
        application=application
    )

    answers = {}
    for i, q in enumerate(vr.questions):
        answers[q] = request.POST.get(f"answer_{i}", "").strip()

    vr.answers = answers
    vr.submitted_at = timezone.now()
    vr.save()

    messages.success(request, "Verification submitted successfully.")
    return redirect("my_applications")


import json
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.urls import reverse

from userapp.models import JobApplication
from userapp.utils.resume_diff import summarize_resume_changes
from aiapp.interview_questions import generate_verification_questions
from employerapp.models import VerificationResponse


from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.urls import reverse
import json

from userapp.models import JobApplication, Notification
from employerapp.models import VerificationResponse
from userapp.utils.resume_diff import summarize_resume_changes
from aiapp.interview_questions import generate_verification_questions

from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.contrib import messages
import json

from userapp.models import JobApplication
from employerapp.models import VerificationResponse



def generate_verification_questions_for_app(request, application_id):
    # ---------------- AUTH ----------------
    employer_id = request.session.get("employer_id")
    if not employer_id:
        messages.error(request, "Not authenticated.")
        return redirect("employer_login")

    if request.method != "POST":
        messages.error(request, "Invalid request.")
        return redirect("employer_applications")

    application = get_object_or_404(
        JobApplication,
        pk=application_id
    )

    # ---------------- OWNERSHIP CHECK ----------------
    if application.job.employer_id != employer_id:
        messages.error(request, "Unauthorized access.")
        return redirect("employer_applications")

    resume = application.resume_obj
    if not resume:
        messages.error(request, "Resume not found.")
        return redirect("employer_applications")

    # ---------- SNAPSHOT ----------
    snapshot_json = application.resume_canonical_json or {}
    if isinstance(snapshot_json, str):
        snapshot_json = json.loads(snapshot_json)

    # ---------- LIVE ----------
    live_json = resume.to_canonical_data() if resume else {}


    # ---------- DIFF ----------
    change_summary = summarize_resume_changes(
        snapshot_json,
        live_json
    )

    # ---------- AI QUESTIONS (EMPLOYER KEY ONLY) ----------
    questions = generate_verification_questions(
        change_summary,
        employer_id=employer_id
    )

    if not questions:
        messages.info(
            request,
            "No clarification questions required."
        )

    # ---------- STORE QUESTIONS ----------
    VerificationResponse.objects.update_or_create(
        application=application,
        defaults={
            "questions": questions,
            "answers": {},
            "submitted_at": None,
        },
    )

    # ==================================================
    # 🔔 NOTIFICATION TO JOBSEEKER
    # ==================================================
    Notification.objects.create(
        user=application.user,
        title="Recruiter sent clarification questions",
        message=(
            f"The recruiter for '{application.job.title}' "
            "has requested additional clarification. "
            "Please respond to continue the verification process."
        ),
        link=f"/verify-resume/{resume.pk}/?app_id={application.pk}"
    )

    messages.success(
        request,
        "Clarification questions sent to applicant."
    )

    # ---------- REDIRECT (UNCHANGED LOGIC) ----------
    url = reverse(
        "verify_resumes",
        kwargs={"resume_id": resume.pk}
    )
    return redirect(f"{url}?app_id={application.pk}")

# def generate_verification_questions_for_app(request, application_id):
#     if request.method != "POST":
#         messages.error(request, "Invalid request.")
#         return redirect("employer_applications")

#     application = get_object_or_404(JobApplication, pk=application_id)

#     resume = application.resume_obj
#     if not resume:
#         messages.error(request, "Resume not found.")
#         return redirect("employer_applications")

#     # ---------- SNAPSHOT ----------
#     snapshot_json = application.resume_canonical_json or {}
#     if isinstance(snapshot_json, str):
#         snapshot_json = json.loads(snapshot_json)

#     # ---------- LIVE ----------
#     live_json = resume.canonical_json or {}

#     # ---------- DIFF ----------
#     change_summary = summarize_resume_changes(snapshot_json, live_json)

#     # ---------- AI QUESTIONS ----------
#     questions = generate_verification_questions(change_summary)

#     if not questions:
#         messages.info(request, "No clarification questions required.")

#     # ---------- STORE QUESTIONS ----------
#     VerificationResponse.objects.update_or_create(
#         application=application,
#         defaults={
#             "questions": questions,
#             "answers": {},
#             "submitted_at": None,
#         },
#     )

#     # ==================================================
#     # 🔔 NOTIFICATION TO JOBSEEKER (NEW)
#     # ==================================================
#     Notification.objects.create(
#         user=application.user,
#         title="Recruiter sent clarification questions",
#         message=(
#             f"The recruiter for '{application.job.title}' "
#             "has requested additional clarification. "
#             "Please respond to continue the verification process."
#         ),
#         link=f"/verify-resume/{resume.pk}/?app_id={application.pk}"
#     )

#     messages.success(request, "Clarification questions sent to applicant.")

#     # ---------- REDIRECT (KEEP YOUR LOGIC) ----------
#     url = reverse("verify_resumes", kwargs={"resume_id": resume.pk})
#     return redirect(f"{url}?app_id={application.pk}")


from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from django.conf import settings
import json

from userapp.models import JobApplication
from aiapp.gemini_helpers import call_gemini_generate
from aiapp.views import build_resume_text, build_job_text

from userapp.utils.resume_text import get_resume_text_for_application

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from django.conf import settings
import json
from aiapp.utils.key import get_effective_gemini_key
from userapp.models import JobApplication
from aiapp.models import CandidateReadinessAssessment
from aiapp.gemini_helpers import call_gemini_generate
@require_POST
# def candidate_readiness_view(request, application_id):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         return JsonResponse(
#             {"ok": False, "error": "Not authenticated"},
#             status=403
#         )

#     application = get_object_or_404(
#         JobApplication,
#         pk=application_id,
#         user_id=user_id
#     )

#     # 🔁 STEP 1: CACHE CHECK
#     existing = getattr(application, "readiness_assessment", None)
#     if existing:
#         return JsonResponse({
#             "ok": True,
#             "cached": True,
#             "readiness_score": existing.score,
#             "verdict": existing.verdict,
#             "strengths": existing.strengths,
#             "gaps": existing.gaps,
#             "resume_risks": existing.resume_risks,
#             "explanation": existing.explanation
#         })

#     resume = application.resume_obj
#     job = application.job

#     if not resume or not job:
#         return JsonResponse({
#             "ok": True,
#             "cached": False,
#             "readiness_score": 0,
#             "verdict": "Unable to Evaluate",
#             "strengths": [],
#             "gaps": [],
#             "resume_risks": [],
#             "explanation": "Resume or job information missing."
#         })

#     # 🔹 AI PROMPT
#     prompt = f"""
# You are a professional career mentor.

# TASK:
# Evaluate how READY the candidate is for this job role.

# INSTRUCTIONS:
# - Think from candidate perspective
# - Consider skills, experience, role alignment
# - Do NOT judge harshly
# - Give improvement-focused feedback
# - List potential hiring concerns (if any)
# - Be factual and neutral
# - Do NOT accuse or assume dishonesty
# - If no risks, return an empty list []

# RETURN JSON ONLY in this exact format:

# {{
#   "readiness_score": <0-100>,
#   "verdict": "Highly Ready | Ready | Partially Ready | Not Ready",
#   "strengths": ["..."],
#   "gaps": ["..."],
#   "resume_risks": ["..."],
#   "explanation": "Short and encouraging explanation"
# }}

# RESUME:
# {build_resume_text(resume)}

# JOB:
# {build_job_text(job)}
# """

#     # ===================== 🔑 ADDED: USER KEY → FALLBACK KEY =====================
#     user_api_key = get_effective_gemini_key(user_id)
#     fallback_api_key = getattr(settings, "GEMINI_API_KEY", None)
#     model = settings.GEMINI_MODEL
#     # ============================================================================

#     try:
#         # 🔵 PRIMARY ATTEMPT (user key OR global key via resolver)
#         print(f"🤖 Gemini using USER key | user_id={user_id}")

#         ai_text = call_gemini_generate(
#             prompt,
#             user_api_key,
#             model
#         )

#         parsed = _safe_json_extract(ai_text)

#         assessment = CandidateReadinessAssessment.objects.create(
#             application=application,
#             score=parsed.get("readiness_score", 0),
#             verdict=parsed.get("verdict", "Unknown"),
#             strengths=[clean_markdown(s) for s in parsed.get("strengths", [])],
#             gaps=[clean_markdown(g) for g in parsed.get("gaps", [])],
#             resume_risks=[clean_markdown(r) for r in parsed.get("resume_risks", [])],
#             explanation=clean_markdown(parsed.get("explanation", "")),
#             source="AI"
#         )

#         return JsonResponse({
#             "ok": True,
#             "cached": False,
#             "readiness_score": assessment.score,
#             "verdict": assessment.verdict,
#             "strengths": assessment.strengths,
#             "gaps": assessment.gaps,
#             "resume_risks": assessment.resume_risks,
#             "explanation": assessment.explanation
#         })

#     except Exception as e:
#         logger.exception("❌ User AI key failed: %s", e)


#         # ===================== 🔁 FALLBACK TO SETTINGS KEY =====================
#         if fallback_api_key and fallback_api_key != user_api_key:
#             try:
#                 print(f"🤖 Gemini using SETTINGS key | user_id={user_id}")

#                 ai_text = call_gemini_generate(
#                     prompt,
#                     fallback_api_key,
#                     model
#                 )

#                 parsed = _safe_json_extract(ai_text)

#                 assessment = CandidateReadinessAssessment.objects.create(
#                     application=application,
#                     score=parsed.get("readiness_score", 0),
#                     verdict=parsed.get("verdict", "Unknown"),
#                     strengths=[clean_markdown(s) for s in parsed.get("strengths", [])],
#                     gaps=[clean_markdown(g) for g in parsed.get("gaps", [])],
#                     resume_risks=[clean_markdown(r) for r in parsed.get("resume_risks", [])],
#                     explanation=clean_markdown(parsed.get("explanation", "")),
#                     source="FALLBACK_AI"
#                 )

#                 return JsonResponse({
#                     "ok": True,
#                     "cached": False,
#                     "readiness_score": assessment.score,
#                     "verdict": assessment.verdict,
#                     "strengths": assessment.strengths,
#                     "gaps": assessment.gaps,
#                     "resume_risks": assessment.resume_risks,
#                     "explanation": assessment.explanation
#                 })

#             except Exception as e:
#                 logger.exception("❌ Fallback AI key also failed: %s", e)
#         # ======================================================================

#     # 🔁 FINAL SAFE FALLBACK (SAVE ONCE)
#     fallback = CandidateReadinessAssessment.objects.create(
#         application=application,
#         score=0,
#         verdict="Unable to Evaluate",
#         strengths=[],
#         gaps=[],
#         resume_risks=[],
#         explanation="AI service unavailable. Try again later.",
#         source="FALLBACK"
#     )

#     return JsonResponse({
#         "ok": True,
#         "cached": False,
#         "readiness_score": fallback.score,
#         "verdict": fallback.verdict,
#         "strengths": [],
#         "gaps": [],
#         "resume_risks": [],
#         "explanation": fallback.explanation
#     })
# def candidate_readiness_view(request, application_id):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         return JsonResponse(
#             {"ok": False, "error": "Not authenticated"},
#             status=403
#         )

#     application = get_object_or_404(
#         JobApplication,
#         pk=application_id,
#         user_id=user_id
#     )

#     # 🔁 STEP 1: CACHE CHECK
#     existing = getattr(application, "readiness_assessment", None)
#     if existing:
#         return JsonResponse({
#             "ok": True,
#             "cached": True,
#             "readiness_score": existing.score,
#             "verdict": existing.verdict,
#             "strengths": existing.strengths,
#             "gaps": existing.gaps,
#             "resume_risks": existing.resume_risks,
#             "explanation": existing.explanation
#         })

#     resume = application.resume_obj
#     job = application.job

#     if not resume or not job:
#         return JsonResponse({
#             "ok": True,
#             "cached": False,
#             "readiness_score": 0,
#             "verdict": "Unable to Evaluate",
#             "strengths": [],
#             "gaps": [],
#             "resume_risks": [],
#             "explanation": "Resume or job information missing."
#         })

#     # 🔹 AI PROMPT (UNCHANGED)
#     prompt = f"""
# You are a professional career mentor.

# TASK:
# Evaluate how READY the candidate is for this job role.

# INSTRUCTIONS:
# - Think from candidate perspective
# - Consider skills, experience, role alignment
# - Do NOT judge harshly
# - Give improvement-focused feedback
# - List potential hiring concerns (if any)
# - Be factual and neutral
# - Do NOT accuse or assume dishonesty
# - If no risks, return an empty list []

# RETURN JSON ONLY in this exact format:

# {{
#   "readiness_score": <0-100>,
#   "verdict": "Highly Ready | Ready | Partially Ready | Not Ready",
#   "strengths": ["..."],
#   "gaps": ["..."],
#   "resume_risks": ["..."],
#   "explanation": "Short and encouraging explanation"
# }}

# RESUME:
# {build_resume_text(resume)}

# JOB:
# {build_job_text(job)}
# """

#     # 🔑 ONLY USER KEY (NO GLOBAL FALLBACK)
#     user_api_key = get_effective_gemini_key(user_id=user_id)
#     model = settings.GEMINI_MODEL

#     if user_api_key:
#         try:
#             print(f"🤖 Gemini using USER key | user_id={user_id}")

#             ai_text = call_gemini_generate(
#                 prompt,
#                 user_api_key,
#                 model
#             )

#             parsed = _safe_json_extract(ai_text)

#             assessment = CandidateReadinessAssessment.objects.create(
#                 application=application,
#                 score=parsed.get("readiness_score", 0),
#                 verdict=parsed.get("verdict", "Unknown"),
#                 strengths=[clean_markdown(s) for s in parsed.get("strengths", [])],
#                 gaps=[clean_markdown(g) for g in parsed.get("gaps", [])],
#                 resume_risks=[clean_markdown(r) for r in parsed.get("resume_risks", [])],
#                 explanation=clean_markdown(parsed.get("explanation", "")),
#                 source="AI"
#             )

#             return JsonResponse({
#                 "ok": True,
#                 "cached": False,
#                 "readiness_score": assessment.score,
#                 "verdict": assessment.verdict,
#                 "strengths": assessment.strengths,
#                 "gaps": assessment.gaps,
#                 "resume_risks": assessment.resume_risks,
#                 "explanation": assessment.explanation
#             })

#         except Exception as e:
#             logger.exception("❌ User AI key failed: %s", e)

#     # 🔁 FINAL SAFE FALLBACK (NO AI, SAVE ONCE)
#     fallback = CandidateReadinessAssessment.objects.create(
#         application=application,
#         score=0,
#         verdict="Unable to Evaluate",
#         strengths=[],
#         gaps=[],
#         resume_risks=[],
#         explanation="AI service unavailable. Try again later.",
#         source="FALLBACK"
#     )

#     return JsonResponse({
#         "ok": True,
#         "cached": False,
#         "readiness_score": fallback.score,
#         "verdict": fallback.verdict,
#         "strengths": [],
#         "gaps": [],
#         "resume_risks": [],
#         "explanation": fallback.explanation
#     })




@require_POST
def candidate_readiness_view(request, application_id):
    user_id = request.session.get("user_id")
    if not user_id:
        return JsonResponse(
            {"ok": False, "error": "Not authenticated"},
            status=403
        )

    application = get_object_or_404(
        JobApplication,
        pk=application_id,
        user_id=user_id
    )

    # 🔁 STEP 1: CACHE CHECK
    existing = getattr(application, "readiness_assessment", None)
    if existing:
        return JsonResponse({
            "ok": True,
            "cached": True,
            "readiness_score": existing.score,
            "verdict": existing.verdict,
            "strengths": existing.strengths,
            "gaps": existing.gaps,
            "resume_risks": existing.resume_risks,
            "explanation": existing.explanation
        })

    resume_text = get_resume_text_for_application(application)
    job = application.job

    if not resume_text or not job:
        return JsonResponse({
            "ok": True,
            "cached": False,
            "readiness_score": 0,
            "verdict": "Unable to Evaluate",
            "strengths": [],
            "gaps": [],
            "resume_risks": [],
            "explanation": "Resume or job information missing."
        })


    # 🔹 AI PROMPT (UNCHANGED)
    prompt = f"""
You are a professional career mentor.

TASK:
Evaluate how READY the candidate is for this job role.

INSTRUCTIONS:
- Think from candidate perspective
- Consider skills, experience, role alignment
- Do NOT judge harshly
- Give improvement-focused feedback
- List potential hiring concerns (if any)
- Be factual and neutral
- Do NOT accuse or assume dishonesty
- If no risks, return an empty list []

RETURN JSON ONLY in this exact format:

{{
  "readiness_score": <0-100>,
  "verdict": "Highly Ready | Ready | Partially Ready | Not Ready",
  "strengths": ["..."],
  "gaps": ["..."],
  "resume_risks": ["..."],
  "explanation": "Short and encouraging explanation"
}}

RESUME:
{resume_text}

JOB:
{build_job_text(job)}
"""

    # 🔑 ONLY USER KEY (NO GLOBAL FALLBACK)
    user_api_key = get_effective_gemini_key(user_id=user_id)
    model = settings.GEMINI_MODEL

    if user_api_key:
        try:
            print(f"🤖 Gemini using USER key | user_id={user_id}")

            ai_text = call_gemini_generate(
                prompt,
                user_api_key,
                model
            )

            parsed = _safe_json_extract(ai_text)

            assessment = CandidateReadinessAssessment.objects.create(
                application=application,
                score=parsed.get("readiness_score", 0),
                verdict=parsed.get("verdict", "Unknown"),
                strengths=[clean_markdown(s) for s in parsed.get("strengths", [])],
                gaps=[clean_markdown(g) for g in parsed.get("gaps", [])],
                resume_risks=[clean_markdown(r) for r in parsed.get("resume_risks", [])],
                explanation=clean_markdown(parsed.get("explanation", "")),
                source="AI"
            )

            return JsonResponse({
                "ok": True,
                "cached": False,
                "readiness_score": assessment.score,
                "verdict": assessment.verdict,
                "strengths": assessment.strengths,
                "gaps": assessment.gaps,
                "resume_risks": assessment.resume_risks,
                "explanation": assessment.explanation
            })

        except Exception as e:
            logger.exception("❌ User AI key failed: %s", e)

    # 🔁 FINAL SAFE FALLBACK (NO AI, SAVE ONCE)
    fallback = CandidateReadinessAssessment.objects.create(
        application=application,
        score=0,
        verdict="Unable to Evaluate",
        strengths=[],
        gaps=[],
        resume_risks=[],
        explanation="AI service unavailable. Try again later.",
        source="FALLBACK"
    )

    return JsonResponse({
        "ok": True,
        "cached": False,
        "readiness_score": fallback.score,
        "verdict": fallback.verdict,
        "strengths": [],
        "gaps": [],
        "resume_risks": [],
        "explanation": fallback.explanation
    })
import re

def _safe_json_extract(text):
    """
    Safely extract JSON from AI output.
    Never crashes UI.
    """
    try:
        # Direct JSON
        return json.loads(text)
    except Exception:
        pass

    try:
        match = re.search(r'(\{.*\})', text, re.S)
        if match:
            return json.loads(match.group(1))
    except Exception:
        pass

    return {}
import re

def clean_markdown(text):
    if not text:
        return ""
    return re.sub(r"\*\*(.*?)\*\*", r"\1", text)

# ---------------- RESUME IFRAME (PDF VIEW) ----------------
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_exempt
from django.shortcuts import get_object_or_404
from django.core.files.storage import default_storage
import os

from userapp.models import JobApplication


@xframe_options_exempt
def resume_iframe_view(request, application_id):
    session_user_id = request.session.get("user_id")
    if not session_user_id:
        return HttpResponseForbidden("Not authenticated")

    app = get_object_or_404(JobApplication, pk=application_id)

    if str(app.user_id) != str(session_user_id):
        return HttpResponseForbidden("Not allowed")

    # ✅ uploaded resume file
    if not app.resume:
        raise Http404("Resume not found")

    file_path = app.resume.path
    if not os.path.exists(file_path):
        raise Http404("Resume file missing")

    response = FileResponse(
        open(file_path, "rb"),
        content_type="application/pdf"
    )
    response["Content-Disposition"] = "inline"
    return response



# ---------------- DOWNLOAD RESUME PDF ----------------
from django.shortcuts import get_object_or_404
from django.http import HttpResponse, HttpResponseForbidden
from django.template.loader import render_to_string
import pdfkit

from userapp.models import Resume


def download_resume(request, resume_id):
    # ---------- AUTH ----------
    user_id = request.session.get("user_id")
    if not user_id:
        return HttpResponseForbidden("Not authenticated")

    # ---------- RESUME ----------
    resume = get_object_or_404(Resume, id=resume_id)

    # ---------- OWNERSHIP CHECK ----------
    if str(resume.owner_id) != str(user_id):
        return HttpResponseForbidden("Not allowed")

    # ---------- CANONICAL DATA ----------
    # JSONField → already dict → NO json.loads
    parsed = resume.canonical_json or {}

    for k, v in parsed.items():
        setattr(resume, k, v)

    # ---------- RENDER PDF ----------
    html = render_to_string("resume_pdf.html", {
        "resume": resume,
        "user": resume.owner,
        "request": request
    })

    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)

    pdf = pdfkit.from_string(html, False, configuration=config)

    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{resume.fullName}_Resume.pdf"'
    )
    return response

# ---------------- JOB DETAIL ----------------
def job_detail(request, job_id):
    job = get_object_or_404(JobPosting, pk=job_id)
    return render(request, "job_detail.html", {"job": job})
from django.http import FileResponse
import io

from django.http import FileResponse
import io

from django.http import FileResponse, Http404
import io
from types import SimpleNamespace

def resume_pdf(request, resume_id):
    """
    Employer-side resume PDF.
    ALWAYS uses JobApplication snapshot (immutable).
    """

    app_id = request.GET.get("app_id")
    if not app_id:
        raise Http404("Application ID missing")

    try:
        application = JobApplication.objects.get(pk=app_id)
    except JobApplication.DoesNotExist:
        raise Http404("Invalid application")

    # 🔒 IMMUTABLE SNAPSHOT
    snapshot = application.resume_canonical_json
    if not snapshot:
        raise Http404("No resume snapshot available")

    # Convert snapshot JSON to object for template
    resume_snapshot = SimpleNamespace(**snapshot)

    pdf_bytes = generate_pdf_bytes_from_template(request, resume_snapshot)

    return FileResponse(
        io.BytesIO(pdf_bytes),
        content_type="application/pdf",
        filename="resume_snapshot.pdf",
    )

from userapp.utils.file_hash import compute_uploaded_file_hash

def anchor_uploaded_resume_onchain(uploaded_resume, user_id):
    """
    Anchor uploaded resume file hash on blockchain.
    Returns: (tx_hash_hex, onchain_candidate, normalized_receipt, chain_name, raw_receipt)
    """

    # ensure local hash exists
    if not uploaded_resume.local_hash:
        uploaded_resume.local_hash = compute_uploaded_file_hash(uploaded_resume)
        uploaded_resume.save(update_fields=["local_hash"])

    user_hash = hashlib.sha256(str(user_id).encode()).hexdigest()
    result = None

    try:
        if callable(send_add_entry_tx_from_hex):
            result = send_add_entry_tx_from_hex(
                user_hash,
                uploaded_resume.local_hash,
                wait_receipt=True
            )
        else:
            result = send_add_entry_tx(
                bytes.fromhex(user_hash),
                bytes.fromhex(uploaded_resume.local_hash),
                wait_receipt=True
            )
    except TypeError:
        # fallback without receipt wait
        if callable(send_add_entry_tx_from_hex):
            result = send_add_entry_tx_from_hex(user_hash, uploaded_resume.local_hash)
        else:
            result = send_add_entry_tx(
                bytes.fromhex(user_hash),
                bytes.fromhex(uploaded_resume.local_hash)
            )

    tx_hash_hex = None
    receipt = None
    chain_name = None

    # normalize return (same style as your resume anchoring)
    if isinstance(result, dict):
        tx_candidate = (
            result.get("tx_hash")
            or result.get("transactionHash")
            or result.get("txHash")
        )
        receipt = result.get("receipt")
        chain_name = result.get("chain") or result.get("network")
        if tx_candidate:
            tx_hash_hex = Web3.toHex(tx_candidate) if isinstance(tx_candidate, (bytes, HexBytes)) else str(tx_candidate)

    elif hasattr(result, "transactionHash"):
        receipt = result
        txh = getattr(result, "transactionHash")
        tx_hash_hex = txh.hex() if hasattr(txh, "hex") else str(txh)

    elif isinstance(result, (bytes, HexBytes)):
        tx_hash_hex = Web3.toHex(result)

    elif isinstance(result, str):
        tx_hash_hex = result

    if tx_hash_hex and not tx_hash_hex.startswith("0x"):
        tx_hash_hex = "0x" + tx_hash_hex

    # extract onchain hash from receipt (reuse your helper)
    onchain_candidate = None
    try:
        if receipt:
            rec = receipt if isinstance(receipt, dict) else dict(receipt)
            onchain_candidate = _extract_onchain_hex_from_receipt(rec)
    except Exception:
        logger.exception("Failed to extract onchain hash from uploaded resume receipt")

    return tx_hash_hex, onchain_candidate, receipt, chain_name, receipt
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.db import transaction

def anchor_uploaded_resume_view(request, resume_id):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    uploaded_resume = get_object_or_404(
        UploadedResume,
        pk=resume_id,
        user_id=user_id
    )

    if uploaded_resume.is_anchored:
        messages.info(request, "Resume is already anchored.")
        return redirect("/my-resume/?type=uploaded")

    try:
        with transaction.atomic():
            tx_hash, onchain_hash, receipt, chain_name, _ = \
                anchor_uploaded_resume_onchain(uploaded_resume, user_id)

            uploaded_resume.tx_hash = tx_hash
            uploaded_resume.onchain_hash = onchain_hash
            uploaded_resume.chain_name = chain_name
            uploaded_resume.is_anchored = True
            uploaded_resume.save()

        messages.success(request, "Resume anchored on blockchain successfully.")

    except Exception as exc:
        logger.exception("Anchoring uploaded resume failed: %s", exc)
        messages.error(request, "Blockchain anchoring failed.")

    return redirect("/my-resume/?type=uploaded")
from userapp.models import UploadedResume
from userapp.models import UploadedResume, UserModel

from django.shortcuts import redirect, render
from django.contrib import messages
from django.db import transaction
import hashlib

from userapp.models import UploadedResume, UserModel


# def upload_resume(request):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         messages.error(request, "Please login first.")
#         return redirect("jobseeker_login")

#     # -------------------------------------------------
#     # Resolve owner (MANDATORY)
#     # -------------------------------------------------
#     try:
#         owner = UserModel.objects.get(pk=user_id)
#     except UserModel.DoesNotExist:
#         try:
#             owner = UserModel.objects.get(user_id=user_id)
#         except UserModel.DoesNotExist:
#             owner = None

#     if owner is None:
#         messages.error(request, "User not found. Please login again.")
#         return redirect("jobseeker_login")

#     # -------------------------------------------------
#     # Handle upload + anchoring
#     # -------------------------------------------------
#     if request.method == "POST":
#         file = request.FILES.get("resume_file")
#         if not file:
#             messages.error(request, "Please select a file.")
#             return redirect("upload_resume")

#         try:
#             with transaction.atomic():
#                 # 1️⃣ Create UploadedResume
#                 uploaded = UploadedResume.objects.create(
#                     user=owner,
#                     original_filename=file.name,
#                     file=file,
#                     file_size=file.size,
#                 )

#                 # 2️⃣ Compute local file hash
#                 h = hashlib.sha256()
#                 with uploaded.file.open("rb") as f:
#                     for chunk in iter(lambda: f.read(8192), b""):
#                         h.update(chunk)
#                 uploaded.local_hash = h.hexdigest()
#                 uploaded.save(update_fields=["local_hash"])

#                 # 3️⃣ Anchor on blockchain
#                 tx_hash, onchain_hash, receipt, chain_name, _ = (
#                     anchor_uploaded_resume_onchain(uploaded, owner.pk)
#                 )

#                 # 4️⃣ Persist blockchain info
#                 uploaded.tx_hash = tx_hash
#                 uploaded.onchain_hash = onchain_hash
#                 uploaded.chain_name = "Ethereum"
#                 uploaded.is_anchored = True
#                 try:
#                     if tx_hash and callable(is_connected) and is_connected():
#                         # Receipt → block number & gas used
#                         receipt = web3.eth.get_transaction_receipt(tx_hash)
#                         uploaded.block_number = receipt.blockNumber
#                         uploaded.gas_used = receipt.gasUsed

#                         # Transaction → gas limit
#                         tx = web3.eth.get_transaction(tx_hash)
#                         uploaded.gas_limit = tx.gas

#                 except Exception:
#                     logger.exception("Failed to fetch blockchain tx details")
#                 uploaded.save(
#                     update_fields=[
#                         "tx_hash",
#                         "onchain_hash",
#                         "chain_name",
#                         "is_anchored",
#                         "block_number",
#                         "gas_used",
#                         "gas_limit",
#                     ]
#                 )

#             messages.success(
#                 request,
#                 "Resume uploaded and anchored on blockchain successfully."
#             )

#         except Exception as exc:
#             logger.exception("Upload + anchoring failed: %s", exc)
#             messages.error(
#                 request,
#                 "Resume uploaded but blockchain anchoring failed."
#             )

#         # Always redirect to uploaded tab
#         return redirect("/my-resume/?type=uploaded")

#     return render(request, "upload_resume.html")
# import hashlib

# def verify_uploaded_resume_hash(uploaded_resume):
#     """
#     Recompute file hash and compare with onchain_hash
#     """
#     if not uploaded_resume.is_anchored:
#         return False, "Resume is not anchored on blockchain."

#     h = hashlib.sha256()
#     with uploaded_resume.file.open("rb") as f:
#         for chunk in iter(lambda: f.read(8192), b""):
#             h.update(chunk)

#     recomputed_hash = h.hexdigest()

#     if recomputed_hash == uploaded_resume.local_hash:

#         return True, "Resume verified successfully. File is authentic."
#     else:
#         return False, "Verification failed. File hash mismatch."
# from django.shortcuts import get_object_or_404, redirect
# from django.contrib import messages

# import hashlib
# from django.shortcuts import render, get_object_or_404, redirect
# from django.contrib import messages

# def verify_uploaded_resume_view(request, resume_id):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         messages.error(request, "Please login first.")
#         return redirect("jobseeker_login")

#     resume = get_object_or_404(
#         UploadedResume,
#         pk=resume_id,
#         user_id=user_id
#     )

#     # -----------------------------
#     # Recompute file hash
#     # -----------------------------
#     h = hashlib.sha256()
#     with resume.file.open("rb") as f:
#         for chunk in iter(lambda: f.read(8192), b""):
#             h.update(chunk)
#     recomputed_hash = h.hexdigest()

#     # -----------------------------
#     # Verification result
#     # -----------------------------
#     is_authentic = (
#         resume.is_anchored and
#         resume.local_hash and
#         recomputed_hash == resume.local_hash
#     )

#     context = {
#         "resume": resume,
#         "recomputed_hash": recomputed_hash,
#         "is_authentic": is_authentic,
#     }

#     return render(request, "uploaded_resume_verify.html", context)

import hashlib
import json
from django.db import transaction
from django.shortcuts import render, redirect
from django.contrib import messages

def upload_resume(request):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    # -------------------------------------------------
    # Resolve owner
    # -------------------------------------------------
    try:
        owner = UserModel.objects.get(pk=user_id)
    except UserModel.DoesNotExist:
        try:
            owner = UserModel.objects.get(user_id=user_id)
        except UserModel.DoesNotExist:
            owner = None

    if owner is None:
        messages.error(request, "User not found. Please login again.")
        return redirect("jobseeker_login")

    # -------------------------------------------------
    # Handle upload
    # -------------------------------------------------
    if request.method == "POST":
        file = request.FILES.get("resume_file")
        if not file:
            messages.error(request, "Please select a file.")
            return redirect("upload_resume")

        try:
            with transaction.atomic():

                # 1️⃣ Create UploadedResume
                uploaded = UploadedResume.objects.create(
                    user=owner,
                    original_filename=file.name,
                    file=file,
                    file_size=file.size,
                )

                # 2️⃣ Compute FILE hash (tamper-proof)
                h = hashlib.sha256()
                with uploaded.file.open("rb") as f:
                    for chunk in iter(lambda: f.read(8192), b""):
                        h.update(chunk)
                uploaded.local_hash = h.hexdigest()

                # 2️⃣.5 Compute METADATA hash (filename + size + time)
                metadata = {
                    "filename": uploaded.original_filename,
                    "file_size": uploaded.file_size,
                    "uploaded_at": uploaded.uploaded_at.isoformat(),
                }
                uploaded.metadata_hash = hashlib.sha256(
                    json.dumps(metadata, sort_keys=True).encode()
                ).hexdigest()

                uploaded.save(update_fields=["local_hash", "metadata_hash"])

                # 3️⃣ Anchor on blockchain (UNCHANGED)
                tx_hash, onchain_hash, receipt, chain_name, _ = (
                    anchor_uploaded_resume_onchain(uploaded, owner.pk)
                )

                # 4️⃣ Persist blockchain info
                uploaded.tx_hash = tx_hash
                uploaded.onchain_hash = onchain_hash
                uploaded.chain_name = "Ethereum"
                uploaded.is_anchored = True

                try:
                    if tx_hash and callable(is_connected) and is_connected():
                        receipt = web3.eth.get_transaction_receipt(tx_hash)
                        uploaded.block_number = receipt.blockNumber
                        uploaded.gas_used = receipt.gasUsed

                        tx = web3.eth.get_transaction(tx_hash)
                        uploaded.gas_limit = tx.gas
                except Exception:
                    logger.exception("Failed to fetch blockchain tx details")

                uploaded.save(
                    update_fields=[
                        "tx_hash",
                        "onchain_hash",
                        "chain_name",
                        "is_anchored",
                        "block_number",
                        "gas_used",
                        "gas_limit",
                    ]
                )

            messages.success(
                request,
                "Resume uploaded and anchored on blockchain successfully."
            )

        except Exception as exc:
            logger.exception("Upload + anchoring failed: %s", exc)
            messages.error(
                request,
                "Resume uploaded but blockchain anchoring failed."
            )

        return redirect("/my-resume/?type=uploaded")

    return render(request, "upload_resume.html")

def verify_uploaded_resume_hash(uploaded_resume):
    if not uploaded_resume.is_anchored:
        return False, "Resume is not anchored on blockchain."

    h = hashlib.sha256()
    with uploaded_resume.file.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)

    recomputed_hash = h.hexdigest()

    if recomputed_hash == uploaded_resume.local_hash:
        return True, "Resume verified successfully. File is authentic."
    else:
        return False, "Verification failed. File hash mismatch."

def verify_uploaded_resume_view(request, resume_id):
    user_id = request.session.get("user_id")
    if not user_id:
        messages.error(request, "Please login first.")
        return redirect("jobseeker_login")

    resume = get_object_or_404(
        UploadedResume,
        pk=resume_id,
        user_id=user_id
    )

    # -----------------------------
    # Recompute FILE hash
    # -----------------------------
    h = hashlib.sha256()
    with resume.file.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    recomputed_file_hash = h.hexdigest()

    file_verified = (
        resume.is_anchored and
        resume.local_hash and
        recomputed_file_hash == resume.local_hash
    )

    # -----------------------------
    # Recompute METADATA hash
    # -----------------------------
    metadata = {
        "filename": resume.original_filename,
        "file_size": resume.file_size,
        "uploaded_at": resume.uploaded_at.isoformat(),
    }

    recomputed_metadata_hash = hashlib.sha256(
        json.dumps(metadata, sort_keys=True).encode()
    ).hexdigest()

    metadata_changed = (
        resume.metadata_hash and
        recomputed_metadata_hash != resume.metadata_hash
    )
    # 🔄 Fetch & persist blockchain details if missing
   # 🔄 Fetch & persist blockchain details if missing
    if resume.tx_hash and is_connected():
        needs_update = (
            resume.block_number is None or
            resume.gas_used is None or
            resume.gas_limit is None
        )

        if needs_update:
            try:
                th = resume.tx_hash
                if not th.startswith("0x"):
                    th = "0x" + th

                receipt = web3.eth.get_transaction_receipt(th)
                tx = web3.eth.get_transaction(th)

                resume.block_number = receipt.blockNumber
                resume.gas_used = receipt.gasUsed
                resume.gas_limit = tx.gas

                resume.save(update_fields=[
                    "block_number",
                    "gas_used",
                    "gas_limit"
                ])
            except Exception:
                pass


    context = {
        "resume": resume,
        "recomputed_hash": recomputed_file_hash,
        "file_verified": file_verified,
        "metadata_changed": metadata_changed,
        "metadata_hash": resume.metadata_hash,
    }

    return render(request, "uploaded_resume_verify.html", context)

from django.shortcuts import get_object_or_404, render
from userapp.models import UploadedResume


def view_uploaded_resume(request, resume_id):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("jobseeker_login")

    uploaded_resume = get_object_or_404(
        UploadedResume,
        pk=resume_id
    )

    return render(
        request,
        "view_uploaded_resume.html",
        {
            "resume": uploaded_resume
        }
    )
