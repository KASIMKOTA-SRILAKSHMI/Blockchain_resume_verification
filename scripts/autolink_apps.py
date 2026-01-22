# scripts/autolink_apps.py
import os
import sys

# -------------------------
# Ensure project root is on sys.path
# -------------------------
# This file lives in D:\blockchain_resume\scripts
# Project root should be D:\blockchain_resume
THIS_FILE = os.path.abspath(__file__)
PROJECT_ROOT = os.path.dirname(os.path.dirname(THIS_FILE))  # .. -> project root
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# -------------------------
# DJANGO SETTINGS + SETUP
# -------------------------
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "blockchain_resume.settings")
import django
django.setup()

# -------------------------
# Main logic
# -------------------------
from django.apps import apps
from django.db import transaction

print("⚡ Auto-Link Script Started (project root: {})".format(PROJECT_ROOT))

# Try to find the JobApplication model in common apps
JobApplication = None
possible_apps = ["jobseeker", "employerapp", "mainapp", "userapp", "job_app", "applications"]
for label in possible_apps:
    try:
        JobApplication = apps.get_model(label, "JobApplication")
        print("✔ Found JobApplication in app:", label)
        break
    except Exception:
        continue

if not JobApplication:
    print("❌ Could not locate JobApplication model. Installed apps:")
    print([c.label for c in apps.get_app_configs()])
    raise SystemExit("JobApplication model not found. Edit possible_apps or check model name.")

Resume = apps.get_model("userapp", "Resume")
print("Using Resume model from app 'userapp'")

qs = JobApplication.objects.filter(resume_obj__isnull=True)
print("Will attempt to link", qs.count(), "applications that are missing resume_obj")

linked = 0
skipped_no_user = 0
skipped_no_resume = 0

for app in qs:
    owner = getattr(app, "user", None)
    if not owner:
        skipped_no_user += 1
        print("Skipping app (no user):", getattr(app, "_id", getattr(app, "id", None)))
        continue

    latest = Resume.objects.filter(owner_id=getattr(owner, "id", None)).order_by("-updated_at").first()
    if not latest:
        skipped_no_resume += 1
        print("No resume found for user", getattr(owner, "id", None), "app:", getattr(app, "_id", getattr(app, "id", None)))
        continue

    with transaction.atomic():
        app.resume_obj = latest
        app.save(update_fields=["resume_obj"])

    linked += 1
    print("Linked app", getattr(app, "_id", getattr(app, "id", None)), "-> resume", latest.id)

print("\n===== SUMMARY =====")
print("✅ Linked:", linked)
print("⛔ Skipped (no user):", skipped_no_user)
print("⚠ Skipped (no resume found):", skipped_no_resume)
print("====================")
