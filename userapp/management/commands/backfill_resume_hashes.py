# userapp/management/commands/backfill_resume_hashes.py
import json
import hashlib
from django.core.management.base import BaseCommand
from django.db import transaction
from userapp.models import Resume   # <-- if your app name is different, change this import

def canonicalize_resume_for_hash(obj):
    payload = {
        "fullName": obj.get("fullName", "") if isinstance(obj, dict) else getattr(obj, "fullName", ""),
        "title": obj.get("title", "") if isinstance(obj, dict) else getattr(obj, "title", ""),
        "email": obj.get("email", "") if isinstance(obj, dict) else getattr(obj, "email", ""),
        "phone": obj.get("phone", "") if isinstance(obj, dict) else getattr(obj, "phone", ""),
        "location": obj.get("location", "") if isinstance(obj, dict) else getattr(obj, "location", ""),
        "summary": obj.get("summary", "") if isinstance(obj, dict) else getattr(obj, "summary", ""),
        "linkedin": obj.get("linkedin", "") if isinstance(obj, dict) else getattr(obj, "linkedin", ""),
        "github": obj.get("github", "") if isinstance(obj, dict) else getattr(obj, "github", ""),
        "education": obj.get("education", []) if isinstance(obj, dict) else getattr(obj, "education", []),
        "experience": obj.get("experience", []) if isinstance(obj, dict) else getattr(obj, "experience", []),
        "projects": obj.get("projects", []) if isinstance(obj, dict) else getattr(obj, "projects", []),
        "skills": sorted(obj.get("skills", [])) if isinstance(obj, dict) else sorted(getattr(obj, "skills", [])),
        "languages": sorted(obj.get("languages", [])) if isinstance(obj, dict) else sorted(getattr(obj, "languages", [])),
        "certifications": sorted(obj.get("certifications", [])) if isinstance(obj, dict) else sorted(getattr(obj, "certifications", [])),
        "achievements": sorted(obj.get("achievements", [])) if isinstance(obj, dict) else sorted(getattr(obj, "achievements", [])),
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)

def compute_sha256_hex(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest().lower()

class Command(BaseCommand):
    help = "Backfill canonical_json and local_hash for Resume records."

    def handle(self, *args, **options):
        qs = Resume.objects.all()
        total = qs.count()
        self.stdout.write(self.style.NOTICE(f"Found {total} resumes. Backfilling..."))
        i = 0
        # Use transaction per object for safety with Djongo
        for r in qs.iterator():
            i += 1
            doc = {
                "fullName": r.fullName,
                "title": r.title,
                "email": r.email,
                "phone": r.phone,
                "location": r.location,
                "summary": r.summary,
                "linkedin": r.linkedin or "",
                "github": r.github or "",
                "education": r.education or [],
                "experience": r.experience or [],
                "projects": r.projects or [],
                "skills": r.skills or [],
                "languages": r.languages or [],
                "certifications": r.certifications or [],
                "achievements": r.achievements or [],
            }
            canonical = canonicalize_resume_for_hash(doc)
            local_hash = compute_sha256_hex(canonical)

            # Save fields (update_fields to avoid touching other columns)
            r.canonical_json = canonical
            r.local_hash = local_hash
            if r.onchain_hash and r.local_hash and r.onchain_hash.lower() == r.local_hash.lower():
                r.blockchain_verified = True
            else:
                r.blockchain_verified = False
            r.save(update_fields=["canonical_json", "local_hash", "blockchain_verified"])

            if i % 50 == 0 or i == total:
                self.stdout.write(f"Processed {i}/{total}")

        self.stdout.write(self.style.SUCCESS("Backfill complete."))
