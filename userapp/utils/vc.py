import json
import hashlib
from django.utils import timezone
from typing import Dict, Any




def build_vc_for_resume(resume_json: Dict[str, Any], issuer_did: str, subject_did: str) -> Dict[str, Any]:

    issuance_date = timezone.now().isoformat()
    credential_subject = resume_json.copy()
    credential_subject["id"] = subject_did


    vc = {
    "@context": ["https://www.w3.org/2018/credentials/v1"],
    "id": f"urn:uuid:{resume_json.get('id')}",
    "type": ["VerifiableCredential", "ResumeCredential"],
    "issuer": issuer_did,
    "issuanceDate": issuance_date,
    "credentialSubject": credential_subject,
    }
    return vc




def sha256_hex_of_json(obj: Dict[str, Any]) -> str:
    """
    Deterministic JSON serialization (sorted keys, compact separators) and sha256 hash.
    Returns 0x-prefixed hex string.
    """
    s = json.dumps(obj, separators=(",", ":"), sort_keys=True)
    h = hashlib.sha256(s.encode("utf-8")).hexdigest()
    return "0x" + h