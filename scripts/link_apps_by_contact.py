# scripts/link_apps_by_contact.py
import os, sys, django
THIS_FILE = os.path.abspath(__file__)
PROJECT_ROOT = os.path.dirname(os.path.dirname(THIS_FILE))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "blockchain_resume.settings")
django.setup()

from django.apps import apps
from django.db import transaction

JobApplication = None
for label in ["userapp","jobseeker","employerapp","mainapp"]:
    try:
        JobApplication = apps.get_model(label, "JobApplication")
        break
    except LookupError:
        continue

if not JobApplication:
    raise SystemExit("JobApplication model not found. Edit possible labels in script.")

Resume = apps.get_model("userapp", "Resume")

DRY_RUN = True   # <-- set False to perform writes
matched = 0
unmatched = []

qs = JobApplication.objects.filter(resume_obj__isnull=True)
print("Total applications missing resume_obj:", qs.count())

for a in qs:
    # Only those that have no user (your problematic rows)
    if getattr(a, "user", None):
        continue
    print("----")
    print("App _id:", getattr(a,"_id", getattr(a,"id", None)))
    print("Applicant name/email/phone:", getattr(a,"full_name", None), getattr(a,"email", None), getattr(a,"phone", None))
    print("Resume file present?:", bool(getattr(a,"resume", None)))
    # try to find resume by exact email
    email = (getattr(a,"email",None) or "").strip().lower()
    phone = (getattr(a,"phone",None) or "").strip()
    candidate_resumes = []
    if email:
        candidate_resumes = list(Resume.objects.filter(email__iexact=email).order_by("-updated_at"))
    if not candidate_resumes and phone:
        candidate_resumes = list(Resume.objects.filter(phone__icontains=phone).order_by("-updated_at"))
    if candidate_resumes:
        print("Found candidate resumes:", [r.id for r in candidate_resumes[:5]])
        if not DRY_RUN:
            with transaction.atomic():
                a.resume_obj = candidate_resumes[0]
                a.save(update_fields=["resume_obj"])
            matched += 1
            print("Linked to resume:", candidate_resumes[0].id)
        else:
            print("DRY_RUN: Would link to", candidate_resumes[0].id)
    else:
        print("No resume matched by email/phone.")
        unmatched.append(getattr(a,"_id",None))

print("==== SUMMARY ====")
print("Matched (would link if DRY_RUN False):", matched)
print("Unmatched (no contact match):", len(unmatched), unmatched)
