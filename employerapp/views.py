from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils import timezone
from mainapp.models import Employer
from .models import JobPosting, EmployerFeedback
from django.http import HttpResponse


# -----------------------------
# Dashboard
# -----------------------------
import traceback
from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse
from employerapp.models import Employer, JobPosting, EmployerFeedback
import traceback
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse
import traceback
import logging

from employerapp.models import Employer, JobPosting, EmployerFeedback
from userapp.models import JobApplication

logger = logging.getLogger(__name__)


def employer_dashboard(request):
    try:
        # --------------------
        # SESSION
        # --------------------
        employer_id = request.session.get("employer_id")
        if not employer_id:
            messages.error(request, "Please login first.")
            return redirect("employer_login")

        employer = get_object_or_404(Employer, employer_id=employer_id)
        just_logged_in = request.session.pop("just_logged_in", False)

        # --------------------
        # JOB COUNT (Djongo safe)
        # --------------------
        try:
            jobs = list(
                JobPosting.objects.filter(
                    employer=employer,
                    is_active=True
                ).order_by()
            )
            job_count = len(jobs)
        except Exception:
            logger.exception("Failed to compute job_count")
            jobs = []
            job_count = 0

        job_ids = [j.pk for j in jobs]

        # --------------------
        # FEEDBACK COUNT
        # --------------------
        try:
            feedback_count = len(
                list(
                    EmployerFeedback.objects.filter(
                        employer=employer
                    ).order_by()
                )
            )
        except Exception:
            logger.exception("Failed to compute feedback_count")
            feedback_count = 0

        # --------------------
        # APPLICATIONS (DJANGO MODEL)
        # NO ORDER BY IN DB (Djongo safe)
        # --------------------
        try:
            apps_qs = JobApplication.objects.filter(
                job_id__in=job_ids
            ).select_related(
                "job", "user", "resume_obj"
            ).order_by()

            applications = list(apps_qs)
        except Exception:
            logger.exception("Failed to fetch applications")
            applications = []

        # --------------------
        # STATUS COUNTS
        # --------------------
        total_apps = len(applications)
        accepted_count = len([a for a in applications if a.status == "Accepted"])
        rejected_count = len([a for a in applications if a.status == "Rejected"])
        shortlisted_count = len([a for a in applications if a.status == "Shortlisted"])
        pending_count = len([a for a in applications if a.status == "Pending"])

        # --------------------
        # RECENT APPLICATIONS (PYTHON SORT)
        # --------------------
        try:
            applications.sort(
                key=lambda a: a.applied_at or "",
                reverse=True
            )
            recent_apps = applications[:8]
        except Exception:
            logger.exception("Failed to compute recent apps")
            recent_apps = []

        # --------------------
        # CONTEXT
        # --------------------
        context = {
            "employer": employer,

            "job_count": job_count,
            "feedback_count": feedback_count,

            "total_apps": total_apps,
            "accepted_count": accepted_count,
            "rejected_count": rejected_count,
            "shortlisted_count": shortlisted_count,
            "pending_count": pending_count,

            "last_login_date": getattr(employer, "last_login_date", None),
            "last_login_time": getattr(employer, "last_login_time", None),
            "no_of_logins": getattr(employer, "no_of_times_login", None),

            "recent_apps": recent_apps,
            "just_logged_in": just_logged_in,
        }

        return render(request, "employer/employer_dashboard.html", context)

    except Exception:
        print("\n\n========== FULL ERROR ==========")
        traceback.print_exc()
        print("================================\n\n")
        return HttpResponse("ERROR -> CHECK TERMINAL FOR TRACEBACK")


# -----------------------------
# Profile
# -----------------------------
def employer_profile(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    return render(request, "employer/employer_profile.html", {"employer": employer})
def employer_edit_profile(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    if request.method == "POST":
        # Profile Update
        employer.name = request.POST.get("name")
        employer.company_name = request.POST.get("company")
        employer.contact = request.POST.get("contact")
        employer.address = request.POST.get("address")

        if request.FILES.get("image"):
            employer.image = request.FILES["image"]

        # Password Update Section
        current_pwd = request.POST.get("current_password")
        new_pwd = request.POST.get("new_password")
        confirm_pwd = request.POST.get("confirm_password")

        # If password fields are filled → validate
        if current_pwd or new_pwd or confirm_pwd:

            if current_pwd != employer.password:
                messages.error(request, "Current password is incorrect!")
                return redirect("employer_edit_profile")

            if new_pwd != confirm_pwd:
                messages.error(request, "New passwords do not match!")
                return redirect("employer_edit_profile")

            if new_pwd == current_pwd:
                messages.error(request, "New password cannot be same as old password!")
                return redirect("employer_edit_profile")

            employer.password = new_pwd

        employer.save()
        messages.success(request, "Profile updated successfully!")

        return redirect("employer_profile")

    return render(request, "employer/employer_edit_profile.html", {"employer": employer})


from django.shortcuts import render, redirect, get_object_or_404
import logging

from employerapp.models import Employer, JobPosting

logger = logging.getLogger(__name__)


def employer_job_postings(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    # --------------------
    # FETCH JOBS (DJONGO SAFE)
    # --------------------
    try:
        jobs_list = list(
            JobPosting.objects.filter(
                employer=employer,
                is_active=True
            ).order_by()   # clears Meta.ordering
        )
    except Exception:
        logger.exception("Failed to fetch job postings for employer %s", employer_id)
        jobs_list = []

    # --------------------
    # SORT IN PYTHON (NEWEST FIRST)
    # --------------------
    try:
        jobs_list.sort(
            key=lambda j: j.posted_at or 0,
            reverse=True
        )
    except Exception:
        logger.exception("Failed to sort job postings for employer %s", employer_id)

    return render(
        request,
        "employer/employer_job_postings.html",
        {"jobs": jobs_list}
    )

def employer_add_job(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    if request.method == "POST":
        JobPosting.objects.create(
            employer=employer,
            title=request.POST.get("title"),
            description=request.POST.get("description"),
            location=request.POST.get("location"),
            employment_type=request.POST.get("employment_type"),
            skills_required=request.POST.get("skills_required"),
            experience_required=request.POST.get("experience_required"),
            education_required=request.POST.get("education_required"),
            salary_range=request.POST.get("salary_range"),
            benefits=request.POST.get("benefits"),
            is_active=True
        )
        messages.success(request, "Job posted successfully")
        return redirect("employer_job_postings")

    return render(request, "employer/employer_add_job.html")


def employer_edit_job(request, id):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)
    job = get_object_or_404(JobPosting, id=id, employer=employer)

    if request.method == "POST":
        job.title = request.POST.get("title")
        job.description = request.POST.get("description")
        job.location = request.POST.get("location")
        job.employment_type = request.POST.get("employment_type")
        job.skills_required = request.POST.get("skills_required")
        job.experience_required = request.POST.get("experience_required")
        job.education_required = request.POST.get("education_required")
        job.salary_range = request.POST.get("salary_range")
        job.benefits = request.POST.get("benefits")
        job.save()
        messages.success(request, "Job updated successfully")
        return redirect("employer_job_postings")

    return render(request, "employer/employer_edit_job.html", {"job": job})


from django.views.decorators.http import require_POST
from django.contrib import messages

@require_POST
def employer_delete_job(request, id):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        messages.error(request, "Please login first.")
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)
    job = get_object_or_404(JobPosting, id=id, employer=employer)

    # soft-delete
    job.is_active = False
    job.save()

    messages.success(request, "Job deactivated successfully")
    return redirect("employer_job_postings")
def analyze_sentiment(review: str, rating: int = None) -> str:
    """
    Lightweight sentiment analyzer.
    Uses rating (if present) + keywords.
    """

    if not review:
        return "Neutral"

    text = review.lower()

    positive_words = [
        "good", "great", "excellent", "amazing", "helpful",
        "professional", "nice", "supportive", "fast", "smooth",
        "satisfied", "happy", "perfect"
    ]

    negative_words = [
        "bad", "worst", "poor", "slow", "rude",
        "unprofessional", "delay", "issue", "problem",
        "disappointed", "unsatisfied", "terrible"
    ]

    score = 0

    for w in positive_words:
        if w in text:
            score += 1

    for w in negative_words:
        if w in text:
            score -= 1

    # ⭐ Rating influence (important)
    if rating is not None:
        if rating >= 4:
            score += 2
        elif rating <= 2:
            score -= 2

    if score > 0:
        return "Positive"
    elif score < 0:
        return "Negative"
    return "Neutral"


# -----------------------------
# Feedback
# -----------------------------
def employer_feedback(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    employer = Employer.objects.get(employer_id=employer_id)

    if request.method == "POST":
        rating = int(request.POST.get("rating", 0))
        review = request.POST.get("review", "").strip()

        sentiment = analyze_sentiment(review, rating)

        EmployerFeedback.objects.create(
            employer=employer,
            rating=rating,
            review=review,
            sentiment=sentiment   # ✅ STORED HERE
        )

        messages.success(
            request,
            f"Feedback submitted successfully! ({sentiment})"
        )
        return redirect("employer_feedback")

    feedbacks = EmployerFeedback.objects.filter(employer=employer)

    return render(
        request,
        "employer/employer_feedback.html",
        {"feedbacks": feedbacks}
    )

# -----------------------------
# Logout
# -----------------------------
def employer_logout(request):
    request.session.flush()  # Remove all session data
    messages.success(request, "Logged out successfully")
    return redirect("employer_login")
from employerapp.models import JobPosting

from mainapp.models import UserModel, Employer


from django.shortcuts import render, redirect
from django.contrib import messages

from employerapp.models import JobPosting  # keep your existing imports
# import JobApplication and Resume from the app where they live
from userapp.models import Resume
from django.apps import apps

def _get_user_pk(user):
    """Return a stable primary identifier for a user model instance.
    Prefer .pk (Django's canonical primary key), fall back to common custom fields.
    """
    if user is None:
        return None
    # canonical Django primary key
    pk = getattr(user, "pk", None)
    if pk:
        return pk
    # common custom fields you might be using
    for alt in ("user_id", "id", "uid"):
        v = getattr(user, alt, None)
        if v:
            return v
    return None




from userapp.models import JobApplication

def update_application_status(request, app_id):
    if request.method != "POST":
        return redirect("employer_applications")

    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    status_value = request.POST.get("status")

    application = get_object_or_404(
        JobApplication,
        pk=app_id,
        job__employer__employer_id=employer_id
    )

    application.status = status_value
    application.save(update_fields=["status"])

    messages.success(request, f"Application marked as {status_value}.")
    return redirect("employer_applications")
def application_status_view(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        messages.error(request, "Please login first.")
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    all_apps = (
        JobApplication.objects
        .filter(job__employer=employer)
        .select_related("job", "user", "resume_obj")
        .order_by("-applied_at")
    )

    return render(request, "employer/application_status_view.html", {
        "all_apps": all_apps
    })
def pending_applications(request):
    employer_id = request.session.get("employer_id")
    employer = get_object_or_404(Employer, employer_id=employer_id)

    apps = (
        JobApplication.objects
        .filter(job__employer=employer, status="Pending")
        .select_related("job", "user", "resume_obj")
        .order_by("-applied_at")
    )

    return render(request, "employer/status_list.html", {
        "applications": apps,
        "title": "Pending Applications"
    })
def accepted_applications(request):
    employer_id = request.session.get("employer_id")
    employer = get_object_or_404(Employer, employer_id=employer_id)

    apps = (
        JobApplication.objects
        .filter(job__employer=employer, status="Accepted")
        .select_related("job", "user", "resume_obj")
        .order_by("-applied_at")
    )

    return render(request, "employer/status_list.html", {
        "applications": apps,
        "title": "Accepted Applications"
    })
def rejected_applications(request):
    employer_id = request.session.get("employer_id")
    employer = get_object_or_404(Employer, employer_id=employer_id)

    apps = (
        JobApplication.objects
        .filter(job__employer=employer, status="Rejected")
        .select_related("job", "user", "resume_obj")
        .order_by("-applied_at")
    )

    return render(request, "employer/status_list.html", {
        "applications": apps,
        "title": "Rejected Applications"
    })
def shortlisted_applications(request):
    employer_id = request.session.get("employer_id")
    employer = get_object_or_404(Employer, employer_id=employer_id)

    apps = (
        JobApplication.objects
        .filter(job__employer=employer, status="Shortlisted")
        .select_related("job", "user", "resume_obj")
        .order_by("-applied_at")
    )

    return render(request, "employer/status_list.html", {
        "applications": apps,
        "title": "Shortlisted Applications"
    })


import ast
import binascii
import json
import logging
import datetime

from django.shortcuts import render, get_object_or_404
from django.utils.timezone import make_aware

from web3 import Web3
from web3.types import HexBytes

from blockchain.web3_conn import web3, get_contract
from userapp.models import Resume

logger = logging.getLogger(__name__)


def _safe_to_hex_lower_no0x(value):
    """
    Convert various on-chain value types to a hex string (lowercase, no 0x).
    Returns None if conversion fails or value is falsy.
    """
    if value is None:
        return None

    # bytes / HexBytes / bytearray
    try:
        if isinstance(value, (bytes, bytearray, HexBytes)) or hasattr(value, "hex"):
            try:
                hex_str = value.hex()
            except Exception:
                try:
                    hex_str = binascii.hexlify(bytes(value)).decode()
                except Exception:
                    hex_str = None
            if hex_str:
                return hex_str.lower().lstrip("0x")
    except Exception:
        pass

    # int
    try:
        if isinstance(value, int):
            return format(value, "x").lower()
    except Exception:
        pass

    # str: could be "0x...", plain hex, or a repr like "b'\xab...'"
    try:
        if isinstance(value, str):
            s = value.strip()
            # bytes literal repr e.g. "b'\xab...'"
            if (s.startswith("b'") and s.endswith("'")) or (s.startswith('b"') and s.endswith('"')):
                try:
                    b = ast.literal_eval(s)
                    return bytes(b).hex().lower()
                except Exception:
                    s = s[2:].strip("'\"")
            return s.lower().lstrip("0x")
    except Exception:
        pass

    # fallback to Web3.toHex
    try:
        hx = Web3.toHex(value)
        if isinstance(hx, str):
            return hx.lower().lstrip("0x")
    except Exception:
        pass

    return None


def _extract_onchain_hash_from_receipt(receipt):
    """
    Try to find a 32-byte hex (>=64 hex chars) candidate inside common receipt places:
    - logs[].data
    - logs[].topics
    Returns the first plausible hex string (no 0x, lowercase) or None.
    """
    if not receipt:
        return None
    # normalize receipt to dict if it's JSON string
    r = receipt
    if isinstance(receipt, str):
        try:
            r = json.loads(receipt)
        except Exception:
            # might be a string repr - give up
            r = None

    if isinstance(r, dict):
        logs = r.get("logs") or r.get("receipt", {}).get("logs") if r.get("receipt") else r.get("logs")
        if logs and isinstance(logs, list):
            for log in logs:
                if not isinstance(log, dict):
                    continue
                # look in data
                data = log.get("data")
                cand = _safe_to_hex_lower_no0x(data)
                if cand and len(cand) >= 64:
                    return cand
                # look in topics
                topics = log.get("topics") or []
                for t in topics:
                    cand = _safe_to_hex_lower_no0x(t)
                    if cand and len(cand) >= 64:
                        return cand
    return None


from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from employerapp.models import Employer, JobPosting
from userapp.models import JobApplication


def employer_applications(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        messages.error(request, "Please login first.")
        return redirect("employer_login")

    employer = get_object_or_404(Employer, employer_id=employer_id)

    # 🔍 get search query
    q = request.GET.get("q", "").strip()

    # 🔥 ONE ORM QUERY — includes verification_response
    applications = (
        JobApplication.objects
        .filter(job__employer=employer)
        .select_related(
            "job",
            "user",
            "resume_obj",
            "uploaded_resume",
            "verification_response",
        )
    )

    # ✅ APPLY SEARCH (job title)
    if q:
        applications = applications.filter(job__title__icontains=q)

    applications = applications.order_by("-applied_at")

    return render(
        request,
        "employer/employer_applications.html",
        {
            "applications": applications,
            "search_query": q,   # optional (nice for template)
        }
    )
# employerapp/views.py
# employerapp/views.py


from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from django.conf import settings

import json

from userapp.models import JobApplication
from aiapp.gemini_helpers import call_gemini_generate
from aiapp.views import build_resume_text, build_job_text
from aiapp.utils.ai_json import extract_json_from_ai


from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from django.conf import settings
import json


# @require_http_methods(["POST"])
# def employer_ai_match_view(request, application_id):
#     employer_id = request.session.get("employer_id")
#     if not employer_id:
#         return JsonResponse(
#             {"ok": False, "error": "Not authenticated"},
#             status=403
#         )

#     application = get_object_or_404(JobApplication, pk=application_id)

#     # 🔒 Ensure employer owns the job
#     if application.job.employer_id != employer_id:
#         return JsonResponse(
#             {"ok": False, "error": "Unauthorized"},
#             status=403
#         )

#     # ✅ 1. RETURN CACHED AI RESULT (NO API CALL)
#     if application.ai_eligibility_score is not None:
#         return JsonResponse({
#             "ok": True,
#             "eligibility_score": application.ai_eligibility_score,
#             "verdict": application.ai_verdict,
#             "strengths": application.ai_strengths or [],
#             "gaps": application.ai_gaps or [],
#             "explanation": application.ai_explanation or ""
#         })

#     resume = application.resume_obj
#     job = application.job

#     if not resume:
#         return JsonResponse(
#             {"ok": False, "error": "Resume missing"},
#             status=404
#         )

#     # 🔹 AI PROMPT
#     prompt = f"""
# You are an experienced HR recruiter.

# TASK:
# Evaluate whether the candidate is eligible for the job.

# GUIDELINES:
# - Consider education, experience, skills relevance, and role fit
# - Think like a human recruiter
# - Avoid keyword matching
# - Be realistic and professional

# RETURN JSON ONLY in this exact format:

# {{
#   "eligibility_score": <0-100>,
#   "verdict": "Highly Eligible | Eligible | Partially Eligible | Not Eligible",
#   "strengths": ["..."],
#   "gaps": ["..."],
#   "explanation": "Short clear justification"
# }}

# RESUME:
# {build_resume_text(resume)}

# JOB DESCRIPTION:
# {build_job_text(job)}
# """

#     # 🔹 2. CALL AI (ONLY ONCE)
#     try:
#         if settings.GEMINI_API_KEY and settings.GEMINI_MODEL:
#             ai_text = call_gemini_generate(
#                 prompt,
#                 settings.GEMINI_API_KEY,
#                 settings.GEMINI_MODEL
#             )

#             parsed = extract_json_from_ai(ai_text)

#             # ✅ 3. SAVE RESULT (CRITICAL)
#             application.ai_eligibility_score = parsed.get("eligibility_score", 0)
#             application.ai_verdict = parsed.get("verdict", "Unknown")
#             application.ai_strengths = parsed.get("strengths", [])
#             application.ai_gaps = parsed.get("gaps", [])
#             application.ai_explanation = parsed.get("explanation", "")
#             application.save(update_fields=[
#                 "ai_eligibility_score",
#                 "ai_verdict",
#                 "ai_strengths",
#                 "ai_gaps",
#                 "ai_explanation"
#             ])

#             return JsonResponse({
#                 "ok": True,
#                 "eligibility_score": application.ai_eligibility_score,
#                 "verdict": application.ai_verdict,
#                 "strengths": application.ai_strengths,
#                 "gaps": application.ai_gaps,
#                 "explanation": application.ai_explanation
#             })

#     except Exception as e:
#         print("❌ AI ERROR:", str(e))

#     # 🔁 4. SAFE FALLBACK
#     return JsonResponse({
#         "ok": True,
#         "eligibility_score": 0,
#         "verdict": "Unable to Evaluate",
#         "strengths": [],
#         "gaps": [],
#         "explanation": "AI could not evaluate eligibility at this time."
#     })
from userapp.utils.resume_text import get_resume_text_for_application
from aiapp.utils.key import get_effective_gemini_key
# @require_http_methods(["POST"])
# def employer_ai_match_view(request, application_id):
#     employer_id = request.session.get("employer_id")
#     if not employer_id:
#         return JsonResponse(
#             {"ok": False, "error": "Not authenticated"},
#             status=403
#         )

#     application = get_object_or_404(JobApplication, pk=application_id)

#     # 🔒 Ensure employer owns the job
#     if application.job.employer_id != employer_id:
#         return JsonResponse(
#             {"ok": False, "error": "Unauthorized"},
#             status=403
#         )

#     # ✅ 1. RETURN CACHED AI RESULT (NO API CALL)
#     if application.ai_eligibility_score is not None:
#         return JsonResponse({
#             "ok": True,
#             "eligibility_score": application.ai_eligibility_score,
#             "verdict": application.ai_verdict,
#             "strengths": application.ai_strengths or [],
#             "gaps": application.ai_gaps or [],
#             "explanation": application.ai_explanation or ""
#         })

#     resume = application.resume_obj
#     job = application.job

#     if not resume:
#         return JsonResponse(
#             {"ok": False, "error": "Resume missing"},
#             status=404
#         )

#     # 🔹 AI PROMPT (UNCHANGED)
#     prompt = f"""
# You are an experienced HR recruiter.

# TASK:
# Evaluate whether the candidate is eligible for the job.

# GUIDELINES:
# - Consider education, experience, skills relevance, and role fit
# - Think like a human recruiter
# - Avoid keyword matching
# - Be realistic and professional

# RETURN JSON ONLY in this exact format:

# {{
#   "eligibility_score": <0-100>,
#   "verdict": "Highly Eligible | Eligible | Partially Eligible | Not Eligible",
#   "strengths": ["..."],
#   "gaps": ["..."],
#   "explanation": "Short clear justification"
# }}

# RESUME:
# {build_resume_text(resume)}

# JOB DESCRIPTION:
# {build_job_text(job)}
# """

#     # 🔑 ONLY EMPLOYER KEY (NO GLOBAL FALLBACK)
#     employer_api_key = get_effective_gemini_key(
#         employer_id=employer_id
#     )
#     model = settings.GEMINI_MODEL

#     if employer_api_key and model:
#         try:
#             ai_text = call_gemini_generate(
#                 prompt,
#                 employer_api_key,
#                 model
#             )

#             parsed = extract_json_from_ai(ai_text)

#             # ✅ 3. SAVE RESULT (CRITICAL)
#             application.ai_eligibility_score = parsed.get("eligibility_score", 0)
#             application.ai_verdict = parsed.get("verdict", "Unknown")
#             application.ai_strengths = parsed.get("strengths", [])
#             application.ai_gaps = parsed.get("gaps", [])
#             application.ai_explanation = parsed.get("explanation", "")
#             application.save(update_fields=[
#                 "ai_eligibility_score",
#                 "ai_verdict",
#                 "ai_strengths",
#                 "ai_gaps",
#                 "ai_explanation"
#             ])

#             return JsonResponse({
#                 "ok": True,
#                 "eligibility_score": application.ai_eligibility_score,
#                 "verdict": application.ai_verdict,
#                 "strengths": application.ai_strengths,
#                 "gaps": application.ai_gaps,
#                 "explanation": application.ai_explanation
#             })

#         except Exception as e:
#             logger.exception("❌ Employer AI key failed: %s", e)

#     # 🔁 4. SAFE FALLBACK (NO AI USED)
#     return JsonResponse({
#         "ok": True,
#         "eligibility_score": 0,
#         "verdict": "Unable to Evaluate",
#         "strengths": [],
#         "gaps": [],
#         "explanation": "AI could not evaluate eligibility at this time."
#     })



def employer_ai_match_view(request, application_id):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return JsonResponse(
            {"ok": False, "error": "Not authenticated"},
            status=403
        )

    application = get_object_or_404(JobApplication, pk=application_id)

    # 🔒 Ensure employer owns the job
    if application.job.employer_id != employer_id:
        return JsonResponse(
            {"ok": False, "error": "Unauthorized"},
            status=403
        )

    # ✅ 1. RETURN CACHED AI RESULT (NO API CALL)
    if application.ai_eligibility_score is not None:
        return JsonResponse({
            "ok": True,
            "eligibility_score": application.ai_eligibility_score,
            "verdict": application.ai_verdict,
            "strengths": application.ai_strengths or [],
            "gaps": application.ai_gaps or [],
            "explanation": application.ai_explanation or ""
        })

    resume = application.resume_obj
    job = application.job
    resume_text = get_resume_text_for_application(application)
    if not resume_text:
        return JsonResponse(
            {"ok": False, "error": "Resume missing"},
            status=404
        )

    # 🔹 AI PROMPT (UNCHANGED)
    prompt = f"""
You are an experienced HR recruiter.

TASK:
Evaluate whether the candidate is eligible for the job.

GUIDELINES:
- Consider education, experience, skills relevance, and role fit
- Think like a human recruiter
- Avoid keyword matching
- Be realistic and professional

RETURN JSON ONLY in this exact format:

{{
  "eligibility_score": <0-100>,
  "verdict": "Highly Eligible | Eligible | Partially Eligible | Not Eligible",
  "strengths": ["..."],
  "gaps": ["..."],
  "explanation": "Short clear justification"
}}

RESUME:
{resume_text}

JOB DESCRIPTION:
{build_job_text(job)}
"""

    # 🔑 ONLY EMPLOYER KEY (NO GLOBAL FALLBACK)
    employer_api_key = get_effective_gemini_key(
        employer_id=employer_id
    )
    model = settings.GEMINI_MODEL

    if employer_api_key and model:
        try:
            ai_text = call_gemini_generate(
                prompt,
                employer_api_key,
                model
            )

            parsed = extract_json_from_ai(ai_text)

            # ✅ 3. SAVE RESULT (CRITICAL)
            application.ai_eligibility_score = parsed.get("eligibility_score", 0)
            application.ai_verdict = parsed.get("verdict", "Unknown")
            application.ai_strengths = parsed.get("strengths", [])
            application.ai_gaps = parsed.get("gaps", [])
            application.ai_explanation = parsed.get("explanation", "")
            application.save(update_fields=[
                "ai_eligibility_score",
                "ai_verdict",
                "ai_strengths",
                "ai_gaps",
                "ai_explanation"
            ])

            return JsonResponse({
                "ok": True,
                "eligibility_score": application.ai_eligibility_score,
                "verdict": application.ai_verdict,
                "strengths": application.ai_strengths,
                "gaps": application.ai_gaps,
                "explanation": application.ai_explanation
            })

        except Exception as e:
            logger.exception("❌ Employer AI key failed: %s", e)

    # 🔁 4. SAFE FALLBACK (NO AI USED)
    return JsonResponse({
        "ok": True,
        "eligibility_score": 0,
        "verdict": "Unable to Evaluate",
        "strengths": [],
        "gaps": [],
        "explanation": "AI could not evaluate eligibility at this time."
    })

from aiapp.models import UserAISettings
def employer_ai_settings(request):
    employer_id = request.session.get("employer_id")
    if not employer_id:
        return redirect("employer_login")

    ai_settings = UserAISettings.objects.filter(employer_id=employer_id).first()

    status = "not_set"
    if ai_settings and ai_settings.encrypted_gemini_key:
        status = ai_settings.status or "active"

    return render(
        request,
        "employer/ai_settings.html",
        {"ai_status": status}
    )

import json
import logging
import hashlib
from typing import Optional, Tuple, Dict, Any
from django.shortcuts import render
from django.db.models import Q

logger = logging.getLogger(__name__)

# Hash helpers (field-level -> overall)
try:
    from userapp.utils.hash_helpers import (
        compute_field_hashes,
        compute_overall_hash_from_field_hashes,
        normalize_hex_no0x as normalize_hex_no0x_helper,
        extract_onchain_hex_from_receipt as extract_onchain_hex_from_receipt_helper,
    )
except Exception:
    compute_field_hashes = None
    compute_overall_hash_from_field_hashes = None
    normalize_hex_no0x_helper = None
    extract_onchain_hex_from_receipt_helper = None
    logger.exception("Failed to import some hash helpers from userapp.utils.hash_helpers")

# web3 (attempt to import your configured web3 instance)
try:
    from blockchain_resume import web3
except Exception:
    try:
        from userapp import web3
    except Exception:
        web3 = None


# -------------------------
# Local helpers
# -------------------------
def _normalize_hex_no0x(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    if normalize_hex_no0x_helper:
        try:
            return normalize_hex_no0x_helper(v)
        except Exception:
            logger.exception("normalize_hex_no0x_helper failed; falling back to crude normalization")
    s = str(v).strip().lower()
    if s.startswith("0x"):
        s = s[2:]
    s = "".join(c for c in s if c in "0123456789abcdef")
    return s or None


def resolve_resume_from_application(app) -> Optional["Resume"]:
    if not app or Resume is None:
        return None

    for attr in ("resume_obj", "resume_obj_id", "resume_id"):
        try:
            candidate = getattr(app, attr, None)
            if not candidate:
                continue
            if isinstance(candidate, (str, int)):
                try:
                    found = Resume.objects.filter(pk=candidate).first()
                    if found:
                        return found
                except Exception:
                    continue
            if hasattr(candidate, "__class__") and getattr(candidate, "_meta", None):
                return candidate
        except Exception:
            continue

    # fallback: try resume_obj_id -> Resume
    try:
        rid = getattr(app, "resume_obj_id", None)
        if rid:
            resume_model = Resume.objects.filter(pk=rid).first()
            if resume_model:
                return resume_model
    except Exception:
        logger.exception("resolve_resume_from_application fallback failed for app %s", getattr(app, "pk", None))

    return None


def resume_to_canonical(resume) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not resume:
        return None, None

    canonical = {
        "full_name": getattr(resume, "full_name", None),
        "email": getattr(resume, "email", None),
        "phone": getattr(resume, "phone", None),
        "education": getattr(resume, "education", None),
        "experience": getattr(resume, "experience", None),
        "projects": getattr(resume, "projects", None),
    }

    canonical_clean = {k: v for k, v in canonical.items() if v is not None}
    canonical_json = json.dumps(canonical_clean, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    return canonical_clean, canonical_json

def normalize_canonical(data: dict) -> dict:
    """
    Remove empty / non-impactful fields to prevent false tamper detection
    """
    return {
        k: v for k, v in data.items()
        if v not in (None, "", [], {}, ())
    }


def summarize_resume_changes(snapshot_data, live_data):
    summary = {
        "added": {},
        "removed": {},
        "modified": {}
    }

    for field in snapshot_data:
        snap_val = snapshot_data.get(field)
        live_val = live_data.get(field)

        if snap_val == live_val:
            continue

        if not snap_val and live_val:
            summary["added"][field] = live_val
        elif snap_val and not live_val:
            summary["removed"][field] = snap_val
        else:
            summary["modified"][field] = {
                "before": snap_val,
                "after": live_val
            }

    return summary
def compute_trust_score(change_summary, field_mismatches, verified):
    score = 100
    reasons = []

    if not verified:
        score -= 30
        reasons.append("Blockchain or snapshot mismatch")

    if change_summary.get("removed"):
        score -= 25
        reasons.append("Resume data removed after application")

    if change_summary.get("modified"):
        score -= 10 * len(change_summary["modified"])
        reasons.append("Resume fields modified")

    if change_summary.get("added"):
        score += 5
        reasons.append("Additional information added")

    score = max(0, min(score, 100))

    if score >= 80:
        level = "Low Risk"
    elif score >= 50:
        level = "Medium Risk"
    else:
        level = "High Risk"

    return {
        "score": score,
        "level": level,
        "reasons": reasons
    }


from django.shortcuts import render
from django.http import Http404
from django.utils import timezone
import json
import logging
from datetime import datetime

from userapp.models import JobApplication
from userapp.utils.hash_helpers import (
    compute_field_hashes,
    compute_overall_hash_from_field_hashes,
)
from employerapp.utils.ai_trust_explainer import generate_trust_explanation
from userapp.utils.resume_diff import summarize_resume_changes
from blockchain.web3_conn import web3, is_connected

logger = logging.getLogger(__name__)


# def verify_resume_view(request, resume_id):
#     """
#     Employer-side resume verification view

#     Responsibilities:
#     ✔ Verify snapshot integrity
#     ✔ Detect resume changes
#     ✔ Compute trust score
#     ✔ Show clarification button if needed

#     ❌ DOES NOT generate AI questions
#     """

#     # --------------------------------------------------
#     # APPLICATION RESOLUTION
#     # --------------------------------------------------
#     app_id = request.GET.get("app_id") or request.POST.get("app_id")

#     if not app_id:
#         raise Http404("Application ID missing")

#     application = (
#         JobApplication.objects
#         .select_related("job", "user", "resume_obj", "verification_response")
#         .filter(pk=app_id)
#         .first()
#     )

#     if not application:
#         return render(
#             request,
#             "employer/verification_result.html",
#             {"error": "Application snapshot not found."},
#         )

#     # --------------------------------------------------
#     # SNAPSHOT (APPLY-TIME DATA)
#     # --------------------------------------------------
#     snapshot_json = application.resume_canonical_json or {}
#     stored_local_hash = application.resume_local_hash
#     stored_onchain_hash = application.resume_onchain_hash
#     tx_hash = application.resume_tx_hash
#     snapshot_data = {}
#     snapshot_field_hashes = {}
#     live_field_hashes = {}
#     snapshot_overall_hash = None
#     live_overall_hash = None
#     field_mismatches = {}
#     change_summary = {"added": {}, "removed": {}, "modified": {}}
#     # --------------------------------------------------
#     # LIVE RESUME (CURRENT STATE)
#     # --------------------------------------------------
#     # --------------------------------------------------
# # LIVE RESUME (CURRENT STATE)
# # --------------------------------------------------
#     resume = application.resume_obj
#     live_json = normalize_canonical(
#         build_live_resume_canonical(resume)
#     )
#     for field, value in snapshot_data.items():
#      if field not in live_json:
#         live_json[field] = value

#     live_field_hashes = compute_field_hashes(
#             live_json,
#             CANONICAL_RESUME_FIELDS
#         )
#     live_overall_hash = compute_overall_hash_from_field_hashes(
#             live_field_hashes
#         )
   
#     # --------------------------------------------------
#     # SAFE DEFAULTS
#     # --------------------------------------------------
#     # snapshot_data = {}
#     # snapshot_field_hashes = {}
#     # live_field_hashes = {}
#     # snapshot_overall_hash = None
#     # live_overall_hash = None
#     # field_mismatches = {}
#     # change_summary = {"added": {}, "removed": {}, "modified": {}}

#     # --------------------------------------------------
#     # HASH COMPUTATION + CHANGE DETECTION
#     # --------------------------------------------------
#     try:
#         # Normalize snapshot JSON
#         if isinstance(snapshot_json, str):
#           snapshot_data = json.loads(snapshot_json)
#         elif isinstance(snapshot_json, dict):
#           snapshot_data = snapshot_json
#         else:
#            snapshot_data = {}

#         snapshot_data = normalize_canonical(snapshot_data)


#         # Snapshot hashes (apply time)
#         snapshot_field_hashes = compute_field_hashes(
#             snapshot_data,
#             snapshot_data.keys()
#         )
#         snapshot_overall_hash = compute_overall_hash_from_field_hashes(
#             snapshot_field_hashes
#         )

#         # Live hashes (current resume)
#         live_field_hashes = compute_field_hashes(
#             live_json,
#             snapshot_data.keys()
#         )
#         live_overall_hash = compute_overall_hash_from_field_hashes(
#             live_field_hashes
#         )

#         # Per-field mismatch detection
#         for field in snapshot_field_hashes:
#             if field not in live_json:
#                     continue
#             if snapshot_field_hashes[field] != live_field_hashes.get(field):
#                 field_mismatches[field] = {
#                     "stored": snapshot_field_hashes[field],
#                     "recomputed": live_field_hashes.get(field),
#                 }

#         # Change summary
#         change_summary = summarize_resume_changes(
#             snapshot_data,
#             live_json
#         )

#     except Exception:
#         logger.exception("Hash recomputation failed")

#     # --------------------------------------------------
#     # FINAL VERIFICATION LOGIC
#     # --------------------------------------------------
#     snapshot_match = snapshot_overall_hash == stored_local_hash
#     onchain_match = stored_local_hash == stored_onchain_hash
#     live_match = live_overall_hash == stored_local_hash

#     verified = snapshot_match and onchain_match
#     tampered = not verified

#     # --------------------------------------------------
#     # CLARIFICATION DECISION (IMPORTANT)
#     # --------------------------------------------------
#     needs_clarification = bool(
#         change_summary.get("added") or
#         change_summary.get("modified")
#     )

#     clarification_sent = bool(
#         hasattr(application, "verification_response") and
#         application.verification_response.questions
#     )

#     clarification_submitted = bool(
#         hasattr(application, "verification_response") and
#         application.verification_response.is_submitted()
#     )

#     # --------------------------------------------------
#     # TRUST FLAGS
#     # --------------------------------------------------
#     trust_flags = []

    

#     if change_summary.get("modified"):
#         trust_flags.append("ℹ️ Resume details updated")

#     if change_summary.get("added"):
#         trust_flags.append("✅ Additional information added")

#     if not trust_flags:
#         trust_flags.append("✅ No changes detected")

#     # --------------------------------------------------
#     # TRUST SCORE + AI EXPLANATION
#     # --------------------------------------------------
#     trust_score = compute_trust_score(
#         change_summary,
#         field_mismatches,
#         verified
#     )

#     ai_explanation = generate_trust_explanation(
#         verified=verified,
#         tampered=tampered,
#         trust_score=trust_score,
#         change_summary=change_summary,
#         field_mismatches=field_mismatches
#     )
#     if ai_explanation:
#         ai_explanation = ai_explanation.replace(
#             "Recommendation:\n",
#             "Recommendation: "
#         )
#     # --------------------------------------------------
#     # BLOCKCHAIN TRANSACTION DETAILS
#     # --------------------------------------------------
#     tx_details = {}

#     if tx_hash and is_connected():
#         try:
#             th = tx_hash if tx_hash.startswith("0x") else "0x" + tx_hash
#             tx = web3.eth.get_transaction(th)
#             receipt = web3.eth.get_transaction_receipt(th)
#             block = web3.eth.get_block(receipt.blockNumber)

#             tx_details = {
#                 "block_number": receipt.blockNumber,
#                 "block_hash": block.hash.hex(),
#                 "timestamp": datetime.fromtimestamp(block.timestamp),
#                 "gas_used": receipt.gasUsed,
#                 "gas_limit": tx.gas,
#                 "from_address": tx["from"],
#                 "to_address": tx["to"],
#             }
#         except Exception:
#             logger.exception("Blockchain fetch failed")

#     # --------------------------------------------------
#     # FINAL CONTEXT
#     # --------------------------------------------------
#     context = {
#         "application": application,

#         # verification status
#         "verified": verified,
#         "tampered": tampered,

#         # hashes
#         "local_hash": live_overall_hash,
#         "stored_hash": stored_local_hash,
#         "onchain_hash": stored_onchain_hash,

#         # blockchain
#         "tx_hash": tx_hash,
#         "tx_details": tx_details,

#         # intelligence
#         "snapshot_json": snapshot_json,
#         "change_summary": change_summary,
#         "trust_flags": trust_flags,
#         "trust_score": trust_score,
#         "ai_explanation": ai_explanation,

#         # clarification flow flags
#         "needs_clarification": needs_clarification,
#         "clarification_sent": clarification_sent,
#         "clarification_submitted": clarification_submitted,

#         # field diffs
#         "local_check": {
#             "field_mismatches": field_mismatches
#         },
#     }
#     print("DEBUG VERIFY:")
#     print("snapshot_match =", snapshot_match)
#     print("onchain_match  =", onchain_match)
#     print("live_match     =", live_match)
#     print("verified       =", verified)
#     print("tampered       =", tampered)

#     return render(
#         request,
#         "employer/verification_result.html",
#         context
#     )





    # # --------------------------------------------------
    # # CANONICAL FIELD DEFINITION (🔥 SINGLE SOURCE OF TRUTH)
    # # --------------------------------------------------
    # CANONICAL_RESUME_FIELDS = [
    #     "fullName",
    #     "title",
    #     "email",
    #     "phone",
    #     "location",
    #     "summary",
    #     "education",
    #     "experience",
    #     "projects",
    #     "skills",
    #     "languages",
    #     "certifications",
    #     "achievements",
    #     "linkedin",
    #     "github",
    # ]

    # def normalize_canonical(data):
    #     """
    #     🔥 CRITICAL FIX
    #     Ensures snapshot & live resume have identical structure
    #     Prevents false tampering due to missing/empty fields
    #     """
    #     if not isinstance(data, dict):
    #         return {}

    #     return {
    #         k: data.get(k)
    #         for k in CANONICAL_RESUME_FIELDS
    #         if k in data and data.get(k) not in (None, "", [], {})
    #     }

    # # --------------------------------------------------
    # # APPLICATION RESOLUTION
    # # --------------------------------------------------
    # app_id = request.GET.get("app_id") or request.POST.get("app_id")
    # if not app_id:
    #     raise Http404("Application ID missing")

    # application = (
    #     JobApplication.objects
    #     .select_related("job", "user", "resume_obj", "verification_response")
    #     .filter(pk=app_id)
    #     .first()
    # )

    # if not application:
    #     return render(
    #         request,
    #         "employer/verification_result.html",
    #         {"error": "Application snapshot not found."},
    #     )

    # # --------------------------------------------------
    # # SNAPSHOT (APPLY-TIME DATA)
    # # --------------------------------------------------
    # snapshot_json = application.resume_canonical_json or {}
    # stored_local_hash = application.resume_local_hash
    # stored_onchain_hash = application.resume_onchain_hash
    # tx_hash = application.resume_tx_hash

    # snapshot_data = {}
    # snapshot_field_hashes = {}
    # live_field_hashes = {}
    # snapshot_overall_hash = None
    # live_overall_hash = None
    # field_mismatches = {}
    # change_summary = {"added": {}, "removed": {}, "modified": {}}

    # # --------------------------------------------------
    # # LIVE RESUME (CURRENT STATE)
    # # --------------------------------------------------
    # resume = application.resume_obj
    # live_json = resume.to_canonical_data()


    # # --------------------------------------------------
    # # NORMALIZE BOTH (🔥 MOST IMPORTANT FIX)
    # # --------------------------------------------------
    # try:
    #     if isinstance(snapshot_json, str):
    #         snapshot_data = json.loads(snapshot_json)
    #     elif isinstance(snapshot_json, dict):
    #         snapshot_data = snapshot_json
    #     else:
    #         snapshot_data = {}

    #     snapshot_data = normalize_canonical(snapshot_data)
    #     live_json = normalize_canonical(live_json)

    # except Exception:
    #     logger.exception("Snapshot normalization failed")

    # # --------------------------------------------------
    # # HASH COMPUTATION + CHANGE DETECTION
    # # --------------------------------------------------
    # try:
    #     snapshot_field_hashes = compute_field_hashes(
    #         snapshot_data,
    #         CANONICAL_RESUME_FIELDS
    #     )
    #     snapshot_overall_hash = compute_overall_hash_from_field_hashes(
    #         snapshot_field_hashes
    #     )

    #     live_field_hashes = compute_field_hashes(
    #         live_json,
    #         CANONICAL_RESUME_FIELDS
    #     )
    #     live_overall_hash = compute_overall_hash_from_field_hashes(
    #         live_field_hashes
    #     )

    #     for field in CANONICAL_RESUME_FIELDS:
    #         if snapshot_field_hashes.get(field) != live_field_hashes.get(field):
    #             if field in snapshot_data or field in live_json:
    #                 field_mismatches[field] = {
    #                     "stored": snapshot_field_hashes.get(field),
    #                     "recomputed": live_field_hashes.get(field),
    #                 }

    #     change_summary = summarize_resume_changes(
    #         snapshot_data,
    #         live_json
    #     )

    # except Exception:
    #     logger.exception("Hash recomputation failed")

    # # --------------------------------------------------
    # # FINAL VERIFICATION LOGIC
    # # --------------------------------------------------
    # snapshot_match = snapshot_overall_hash == stored_local_hash
    # onchain_match = stored_local_hash == stored_onchain_hash
    # live_match = live_overall_hash == stored_local_hash

    # verified = snapshot_match and onchain_match and live_match
    # tampered = not verified

    # # --------------------------------------------------
    # # CLARIFICATION DECISION
    # # --------------------------------------------------
    # needs_clarification = bool(
    #     change_summary.get("added") or
    #     change_summary.get("modified")
    # )

    # clarification_sent = bool(
    #     hasattr(application, "verification_response") and
    #     application.verification_response.questions
    # )

    # clarification_submitted = bool(
    #     hasattr(application, "verification_response") and
    #     application.verification_response.is_submitted()
    # )

    # # --------------------------------------------------
    # # TRUST FLAGS
    # # --------------------------------------------------
    # trust_flags = []

    # if change_summary.get("modified"):
    #     trust_flags.append("ℹ️ Resume details updated")

    # if change_summary.get("added"):
    #     trust_flags.append("✅ Additional information added")

    # if not trust_flags:
    #     trust_flags.append("✅ No changes detected")

    # # --------------------------------------------------
    # # TRUST SCORE
    # # --------------------------------------------------
    # trust_score = compute_trust_score(
    #     change_summary,
    #     field_mismatches,
    #     verified
    # )

    # # --------------------------------------------------
    # # BLOCKCHAIN TRANSACTION DETAILS
    # # --------------------------------------------------
    # tx_details = {}

    # if tx_hash and is_connected():
    #     try:
    #         th = tx_hash if tx_hash.startswith("0x") else "0x" + tx_hash
    #         tx = web3.eth.get_transaction(th)
    #         receipt = web3.eth.get_transaction_receipt(th)
    #         block = web3.eth.get_block(receipt.blockNumber)

    #         tx_details = {
    #             "block_number": receipt.blockNumber,
    #             "block_hash": block.hash.hex(),
    #             "timestamp": datetime.fromtimestamp(block.timestamp),
    #             "gas_used": receipt.gasUsed,
    #             "gas_limit": tx.gas,
    #             "from_address": tx["from"],
    #             "to_address": tx["to"],
    #         }
    #     except Exception:
    #         logger.exception("Blockchain fetch failed")

    # # --------------------------------------------------
    # # DEBUG (KEEP THIS FOR NOW)
    # # --------------------------------------------------
    # print("DEBUG VERIFY:")
    # print("snapshot_match =", snapshot_match)
    # print("onchain_match  =", onchain_match)
    # print("live_match     =", live_match)
    # print("verified       =", verified)
    # print("tampered       =", tampered)

    # # --------------------------------------------------
    # # FINAL CONTEXT
    # # --------------------------------------------------
    # context = {
    #     "application": application,

    #     "verified": verified,
    #     "tampered": tampered,

    #     "local_hash": live_overall_hash,
    #     "stored_hash": stored_local_hash,
    #     "onchain_hash": stored_onchain_hash,

    #     "tx_hash": tx_hash,
    #     "tx_details": tx_details,

    #     "snapshot_json": snapshot_json,
    #     "change_summary": change_summary,
    #     "trust_flags": trust_flags,
    #     "trust_score": trust_score,

    #     "needs_clarification": needs_clarification,
    #     "clarification_sent": clarification_sent,
    #     "clarification_submitted": clarification_submitted,

    #     "local_check": {
    #         "field_mismatches": field_mismatches
    #     },
    # }

    # return render(
    #     request,
    #     "employer/verification_result.html",
    #     context
    # )


# def verify_resume_view(request, resume_id):
#     """
#     Employer-side resume verification view

#     Responsibilities:
#     ✔ Verify snapshot integrity
#     ✔ Detect resume changes
#     ✔ Compute trust score
#     ✔ Show clarification button if needed

#     ❌ DOES NOT generate AI questions
#     """

#     # --------------------------------------------------
#     # APPLICATION RESOLUTION
#     # --------------------------------------------------
#     app_id = request.GET.get("app_id") or request.POST.get("app_id")

#     if not app_id:
#         raise Http404("Application ID missing")

#     application = (
#         JobApplication.objects
#         .select_related("job", "user", "resume_obj", "verification_response")
#         .filter(pk=app_id)
#         .first()
#     )

#     if not application:
#         return render(
#             request,
#             "employer/verification_result.html",
#             {"error": "Application snapshot not found."},
#         )

#     # --------------------------------------------------
#     # SNAPSHOT (APPLY-TIME DATA)
#     # --------------------------------------------------
#     snapshot_json = application.resume_canonical_json or {}
#     stored_local_hash = application.resume_local_hash
#     stored_onchain_hash = application.resume_onchain_hash
#     tx_hash = application.resume_tx_hash

#     # --------------------------------------------------
#     # LIVE RESUME (CURRENT STATE)
#     # --------------------------------------------------
#     resume = application.resume_obj
#     # live_json = resume.canonical_json if resume and resume.canonical_json else {}
#     live_json = resume.to_canonical_data() if resume else {}


#     # --------------------------------------------------
#     # SAFE DEFAULTS
#     # --------------------------------------------------
#     snapshot_data = {}
#     snapshot_field_hashes = {}
#     live_field_hashes = {}
#     snapshot_overall_hash = None
#     live_overall_hash = None
#     field_mismatches = {}
#     change_summary = {"added": {}, "removed": {}, "modified": {}}

#     # --------------------------------------------------
#     # HASH COMPUTATION + CHANGE DETECTION
#     # --------------------------------------------------
#     try:
#         # Normalize snapshot JSON
#         if isinstance(snapshot_json, str):
#             snapshot_data = json.loads(snapshot_json)
#         elif isinstance(snapshot_json, dict):
#             snapshot_data = snapshot_json

#         # Snapshot hashes (apply time)
#         snapshot_field_hashes = compute_field_hashes(
#             snapshot_data,
#             snapshot_data.keys()
#         )
#         snapshot_overall_hash = compute_overall_hash_from_field_hashes(
#             snapshot_field_hashes
#         )

#         # Live hashes (current resume)
#         live_field_hashes = compute_field_hashes(
#             live_json,
#             snapshot_data.keys()
#         )
#         live_overall_hash = compute_overall_hash_from_field_hashes(
#             live_field_hashes
#         )

#         # Per-field mismatch detection
#         for field in snapshot_field_hashes:
#             if snapshot_field_hashes[field] != live_field_hashes.get(field):
#                 field_mismatches[field] = {
#                     "stored": snapshot_field_hashes[field],
#                     "recomputed": live_field_hashes.get(field),
#                 }

#         # Change summary
#         change_summary = summarize_resume_changes(
#             snapshot_data,
#             live_json
#         )

#     except Exception:
#         logger.exception("Hash recomputation failed")

#     # --------------------------------------------------
#     # FINAL VERIFICATION LOGIC
#     # --------------------------------------------------
#     snapshot_match = snapshot_overall_hash == stored_local_hash
#     onchain_match = stored_local_hash == stored_onchain_hash
#     live_match = live_overall_hash == stored_local_hash

#     verified = snapshot_match and onchain_match and live_match
#     tampered = not verified

#     # --------------------------------------------------
#     # CLARIFICATION DECISION (IMPORTANT)
#     # --------------------------------------------------
#     needs_clarification = bool(
#         change_summary.get("added") or
#         change_summary.get("modified")
#     )

#     clarification_sent = bool(
#         hasattr(application, "verification_response") and
#         application.verification_response.questions
#     )

#     clarification_submitted = bool(
#         hasattr(application, "verification_response") and
#         application.verification_response.is_submitted()
#     )

#     # --------------------------------------------------
#     # TRUST FLAGS
#     # --------------------------------------------------
#     trust_flags = []

#     if change_summary.get("removed"):
#         trust_flags.append("⚠️ Information removed after application")

#     if change_summary.get("modified"):
#         trust_flags.append("ℹ️ Resume details updated")

#     if change_summary.get("added"):
#         trust_flags.append("✅ Additional information added")

#     if not trust_flags:
#         trust_flags.append("✅ No changes detected")

#     # --------------------------------------------------
#     # TRUST SCORE + AI EXPLANATION
#     # --------------------------------------------------
#     trust_score = compute_trust_score(
#         change_summary,
#         field_mismatches,
#         verified
#     )

#     ai_explanation = generate_trust_explanation(
#         employer_id=application.job.employer_id,
#         verified=verified,
#         tampered=tampered,
#         trust_score=trust_score,
#         change_summary=change_summary,
#         field_mismatches=field_mismatches
#     )

#     if ai_explanation:
#         ai_explanation = ai_explanation.replace(
#             "Recommendation:\n",
#             "Recommendation: "
#         )

#     # --------------------------------------------------
#     # BLOCKCHAIN TRANSACTION DETAILS
#     # --------------------------------------------------
#     tx_details = {}

#     if tx_hash and is_connected():
#         try:
#             th = tx_hash if tx_hash.startswith("0x") else "0x" + tx_hash
#             tx = web3.eth.get_transaction(th)
#             receipt = web3.eth.get_transaction_receipt(th)
#             block = web3.eth.get_block(receipt.blockNumber)

#             tx_details = {
#                 "block_number": receipt.blockNumber,
#                 "block_hash": block.hash.hex(),
#                 "timestamp": datetime.fromtimestamp(block.timestamp),
#                 "gas_used": receipt.gasUsed,
#                 "gas_limit": tx.gas,
#                 "from_address": tx["from"],
#                 "to_address": tx["to"],
#             }

#         except Exception:
#             logger.exception("Blockchain fetch failed")

#     # --------------------------------------------------
#     # FINAL CONTEXT
#     # --------------------------------------------------
#     context = {
#         "application": application,

#         # verification status
#         "verified": verified,
#         "tampered": tampered,

#         # hashes
#         "local_hash": live_overall_hash,
#         "stored_hash": stored_local_hash,
#         "onchain_hash": stored_onchain_hash,

#         # blockchain
#         "tx_hash": tx_hash,
#         "tx_details": tx_details,

#         # intelligence
#         "snapshot_json": snapshot_json,
#         "change_summary": change_summary,
#         "trust_flags": trust_flags,
#         "trust_score": trust_score,
#         "ai_explanation": ai_explanation,

#         # clarification flow flags
#         "needs_clarification": needs_clarification,
#         "clarification_sent": clarification_sent,
#         "clarification_submitted": clarification_submitted,

#         # field diffs
#         "local_check": {
#             "field_mismatches": field_mismatches
#         },
#     }

#     return render(
#         request,
#         "employer/verification_result.html",
#         context
#     )


def verify_resume_view(request, resume_id):
    """
    Employer-side resume verification view

    Responsibilities:
    ✔ Verify snapshot integrity
    ✔ Detect resume changes
    ✔ Compute trust score
    ✔ Show clarification button if needed

    ❌ DOES NOT generate AI questions
    """

    # --------------------------------------------------
    # APPLICATION RESOLUTION
    # --------------------------------------------------
    app_id = request.GET.get("app_id") or request.POST.get("app_id")

    if not app_id:
        raise Http404("Application ID missing")

    application = (
        JobApplication.objects
        .select_related("job", "user", "resume_obj", "verification_response")
        .filter(pk=app_id)
        .first()
    )

    if not application:
        return render(
            request,
            "employer/verification_result.html",
            {"error": "Application snapshot not found."},
        )

    # --------------------------------------------------
    # SNAPSHOT (APPLY-TIME DATA)
    # --------------------------------------------------
    snapshot_json = application.resume_canonical_json or {}
    stored_local_hash = application.resume_local_hash
    stored_onchain_hash = application.resume_onchain_hash
    tx_hash = application.resume_tx_hash

    # --------------------------------------------------
    # LIVE RESUME (CURRENT STATE)
    # --------------------------------------------------
    resume = application.resume_obj
    # live_json = resume.canonical_json if resume and resume.canonical_json else {}
    live_json = resume.to_canonical_data() if resume else {}


    # --------------------------------------------------
    # SAFE DEFAULTS
    # --------------------------------------------------
    snapshot_data = {}
    snapshot_field_hashes = {}
    live_field_hashes = {}
    snapshot_overall_hash = None
    live_overall_hash = None
    field_mismatches = {}
    change_summary = {"added": {}, "removed": {}, "modified": {}}

    # --------------------------------------------------
    # HASH COMPUTATION + CHANGE DETECTION
    # --------------------------------------------------
    try:
        # Normalize snapshot JSON
        if isinstance(snapshot_json, str):
            snapshot_data = json.loads(snapshot_json)
        elif isinstance(snapshot_json, dict):
            snapshot_data = snapshot_json

        # Snapshot hashes (apply time)
        snapshot_field_hashes = compute_field_hashes(
            snapshot_data,
            snapshot_data.keys()
        )
        snapshot_overall_hash = compute_overall_hash_from_field_hashes(
            snapshot_field_hashes
        )

        # Live hashes (current resume)
        live_field_hashes = compute_field_hashes(
            live_json,
            snapshot_data.keys()
        )
        live_overall_hash = compute_overall_hash_from_field_hashes(
            live_field_hashes
        )

        # Per-field mismatch detection
        for field in snapshot_field_hashes:
            if snapshot_field_hashes[field] != live_field_hashes.get(field):
                field_mismatches[field] = {
                    "stored": snapshot_field_hashes[field],
                    "recomputed": live_field_hashes.get(field),
                }

        # Change summary
        change_summary = summarize_resume_changes(
            snapshot_data,
            live_json
        )

    except Exception:
        logger.exception("Hash recomputation failed")

    # --------------------------------------------------
    # FINAL VERIFICATION LOGIC
    # --------------------------------------------------
    snapshot_match = snapshot_overall_hash == stored_local_hash
    onchain_match = stored_local_hash == stored_onchain_hash
    live_match = live_overall_hash == stored_local_hash

    verified = snapshot_match and onchain_match and live_match
    tampered = not verified

    # --------------------------------------------------
    # CLARIFICATION DECISION (IMPORTANT)
    # --------------------------------------------------
    needs_clarification = bool(
        change_summary.get("added") or
        change_summary.get("modified")
    )

    clarification_sent = bool(
        hasattr(application, "verification_response") and
        application.verification_response.questions
    )

    clarification_submitted = bool(
        hasattr(application, "verification_response") and
        application.verification_response.is_submitted()
    )

    # --------------------------------------------------
    # TRUST FLAGS
    # --------------------------------------------------
    trust_flags = []

    if change_summary.get("removed"):
        trust_flags.append("⚠️ Information removed after application")

    if change_summary.get("modified"):
        trust_flags.append("ℹ️ Resume details updated")

    if change_summary.get("added"):
        trust_flags.append("✅ Additional information added")

    if not trust_flags:
        trust_flags.append("✅ No changes detected")

    # --------------------------------------------------
    # TRUST SCORE + AI EXPLANATION
    # --------------------------------------------------
    trust_score = compute_trust_score(
        change_summary,
        field_mismatches,
        verified
    )

    ai_explanation = generate_trust_explanation(
        employer_id=application.job.employer_id,
        verified=verified,
        tampered=tampered,
        trust_score=trust_score,
        change_summary=change_summary,
        field_mismatches=field_mismatches
    )

    if ai_explanation:
        ai_explanation = ai_explanation.replace(
            "Recommendation:\n",
            "Recommendation: "
        )

    # --------------------------------------------------
    # BLOCKCHAIN TRANSACTION DETAILS
    # --------------------------------------------------
    tx_details = {}

    if tx_hash and is_connected():
        try:
            th = tx_hash if tx_hash.startswith("0x") else "0x" + tx_hash
            tx = web3.eth.get_transaction(th)
            receipt = web3.eth.get_transaction_receipt(th)
            block = web3.eth.get_block(receipt.blockNumber)

            tx_details = {
                "block_number": receipt.blockNumber,
                "block_hash": block.hash.hex(),
                "timestamp": datetime.fromtimestamp(block.timestamp),
                "gas_used": receipt.gasUsed,
                "gas_limit": tx.gas,
                "from_address": tx["from"],
                "to_address": tx["to"],
            }

        except Exception:
            logger.exception("Blockchain fetch failed")

    # --------------------------------------------------
    # FINAL CONTEXT
    # --------------------------------------------------
    context = {
        "application": application,

        # verification status
        "verified": verified,
        "tampered": tampered,

        # hashes
        "local_hash": live_overall_hash,
        "stored_hash": stored_local_hash,
        "onchain_hash": stored_onchain_hash,

        # blockchain
        "tx_hash": tx_hash,
        "tx_details": tx_details,

        # intelligence
        "snapshot_json": snapshot_json,
        "change_summary": change_summary,
        "trust_flags": trust_flags,
        "trust_score": trust_score,
        "ai_explanation": ai_explanation,

        # clarification flow flags
        "needs_clarification": needs_clarification,
        "clarification_sent": clarification_sent,
        "clarification_submitted": clarification_submitted,

        # field diffs
        "local_check": {
            "field_mismatches": field_mismatches
        },
    }

    return render(
        request,
        "employer/verification_result.html",
        context
    )

def employer_verify_uploaded_resume(request, uploaded_id):
    """
    Employer-side verification for uploaded resumes only
    """
    employer_id = request.session.get("employer_id")
    if not employer_id:
        messages.error(request, "Please login first.")
        return redirect("employer_login")

    app_id = request.GET.get("app_id")
    if not app_id:
        raise Http404("Application ID missing")

    # --------------------------------------------------
    # Fetch application + ownership validation
    # --------------------------------------------------
    application = (
        JobApplication.objects
        .select_related("job", "uploaded_resume")
        .filter(
            pk=app_id,
            job__employer_id=employer_id,     # 🔐 ownership check
            uploaded_resume_id=uploaded_id    # 🔐 URL integrity check
        )
        .first()
    )

    if not application:
        return render(
            request,
            "employer/uploaded_verification_result.html",
            {"error": "Uploaded resume snapshot not found or access denied."}
        )

    uploaded = application.uploaded_resume

    # --------------------------------------------------
    # SNAPSHOT (stored at upload time)
    # --------------------------------------------------
    stored_local_hash = uploaded.local_hash
    stored_onchain_hash = uploaded.onchain_hash
    tx_hash = uploaded.tx_hash

    # --------------------------------------------------
    # LIVE HASH (recompute from file)
    # --------------------------------------------------
    h = hashlib.sha256()
    with uploaded.file.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    live_hash = h.hexdigest()

    # --------------------------------------------------
    # VERIFICATION LOGIC
    # --------------------------------------------------
    snapshot_match = live_hash == stored_local_hash
    onchain_match = stored_local_hash == stored_onchain_hash

    verified = snapshot_match and onchain_match
    tampered = not verified

    # --------------------------------------------------
    # BLOCKCHAIN DETAILS
    # --------------------------------------------------
    tx_details = {}

    if tx_hash and is_connected():
        try:
            th = tx_hash if tx_hash.startswith("0x") else "0x" + tx_hash
            tx = web3.eth.get_transaction(th)
            receipt = web3.eth.get_transaction_receipt(th)
            block = web3.eth.get_block(receipt.blockNumber)

            tx_details = {
                "block_number": receipt.blockNumber,
                "block_hash": block.hash.hex(),
                "timestamp": datetime.fromtimestamp(block.timestamp),
                "gas_used": receipt.gasUsed,
                "gas_limit": tx.gas,
                "from_address": tx["from"],
                "to_address": tx["to"],
            }
        except Exception:
            logger.exception("Blockchain fetch failed")

    return render(
        request,
        "employer/uploaded_verification_result.html",
        {
            "application": application,
            "uploaded_resume": uploaded,
            "verified": verified,
            "tampered": tampered,
            "live_hash": live_hash,
            "stored_hash": stored_local_hash,
            "onchain_hash": stored_onchain_hash,
            "tx_hash": tx_hash,
            "tx_details": tx_details,
        }
    )


import json
import csv
import logging
from django.shortcuts import render
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.utils import timezone

   # adjust import path if needed
from userapp.models import ResumeAnchor, Resume
from blockchain.web3_conn import is_connected, web3  # your existing web3 helpers

logger = logging.getLogger(__name__)

def fetch_tx_and_block(tx_hash: str):
    if not tx_hash:
        return None
    try:
        if not is_connected():
            return {"error": "web3 not connected", "tx_hash": tx_hash}
        # transaction receipt and tx; guard with try/except for missing tx/receipt
        receipt = web3.eth.get_transaction_receipt(tx_hash)
        tx = web3.eth.get_transaction(tx_hash)
        block = web3.eth.get_block(receipt.blockNumber) if receipt and getattr(receipt, "blockNumber", None) is not None else None

        return {
            "tx_hash": tx_hash,
            "tx": {
                "from": tx['from'] if tx else None,
                "to": tx['to'] if tx else None,
                "value": int(tx['value']) if tx and 'value' in tx else None,
                "nonce": tx['nonce'] if tx else None,
                "gas": tx['gas'] if tx else None,
                "gasPrice": int(tx['gasPrice']) if tx and 'gasPrice' in tx else None,
                "input": tx['input'] if tx else None,
            } if tx else None,
            "receipt": {
                "status": getattr(receipt, 'status', None),
                "gasUsed": getattr(receipt, 'gasUsed', None),
                "logs": [dict(l) for l in receipt.logs] if receipt and hasattr(receipt, 'logs') else None,
                "contractAddress": getattr(receipt, 'contractAddress', None),
            } if receipt else None,
            "block": {
                "number": getattr(block, 'number', None),
                "hash": block.hash.hex() if block and hasattr(block, 'hash') else None,
                "timestamp": timezone.make_aware(timezone.datetime.fromtimestamp(block.timestamp)) if block and hasattr(block, 'timestamp') else None,
            } if block else None
        }
    except Exception as e:
        logger.exception("fetch_tx_and_block error for %s: %s", tx_hash, e)
        return {"error": str(e), "tx_hash": tx_hash}

from django.core.paginator import Paginator

from django.shortcuts import render
from django.core.paginator import Paginator
from django.contrib import messages
import logging

from employerapp.models import Employer, JobPosting
from userapp.models import Resume, ResumeAnchor, JobApplication


logger = logging.getLogger(__name__)


def application_blockchain_history(request):
    """
    SQL-ONLY blockchain history
    - JobApplication via ORM
    - Resume / ResumeAnchor via ORM
    - Python-side filtering & sorting
    """

    # --------------------
    # Optional: restrict to employer's jobs
    # --------------------
    employer_id = request.session.get("employer_id")
    employer = None

    if employer_id:
        employer = Employer.objects.filter(employer_id=employer_id).first()

    # --------------------
    # 1) Fetch applications (SQL)
    # --------------------
    try:
        qs = JobApplication.objects.select_related(
            "job", "user", "resume_obj",  "uploaded_resume"
        )

        if employer:
            job_ids = JobPosting.objects.filter(
                employer=employer
            ).values_list("pk", flat=True)

            qs = qs.filter(job_id__in=job_ids)

        applications = list(qs)

    except Exception:
        logger.exception("Failed to fetch JobApplication records")
        applications = []

    # --------------------
    # 2) Sort by applied_at (newest first)
    # --------------------
    try:
        applications.sort(
            key=lambda a: a.applied_at or "",
            reverse=True
        )
    except Exception:
        logger.exception("Failed to sort applications")

    # --------------------
    # 3) Paginate
    # --------------------
    paginator = Paginator(applications, 25)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    entries = []

    # --------------------
    # 4) Build blockchain entries
    # --------------------
    # --------------------
# 4) Build blockchain entries
# --------------------
    for app in page_obj:
        resume_obj = app.resume_obj
        uploaded = app.uploaded_resume

        anchor = None
        anchor_chain = None

        # ---------------- CREATED RESUME ----------------
        if resume_obj:
            try:
                anchors = list(
                    ResumeAnchor.objects.filter(resume=resume_obj)
                )
                if anchors:
                    anchor = max(
                        anchors,
                        key=lambda x: x.created_at or 0
                    )
            except Exception:
                logger.exception(
                    "Failed to load ResumeAnchor for resume %s",
                    getattr(resume_obj, "pk", None)
                )

            tx_hash = (
                anchor.tx_hash if anchor and anchor.tx_hash
                else getattr(app, "resume_tx_hash", None)
            )

            if tx_hash:
                try:
                    anchor_chain = fetch_tx_and_block(tx_hash)
                except Exception:
                    logger.exception("Blockchain fetch failed for %s", tx_hash)

        # ---------------- UPLOADED RESUME ----------------
        elif uploaded and uploaded.tx_hash:
            anchor_chain = {
                "tx_hash": uploaded.tx_hash,
                "block": {
                    "number": uploaded.block_number,
                    "timestamp": uploaded.uploaded_at,
                },
                "receipt": {
                    "gasUsed": uploaded.gas_used,
                    "status": 1,
                },
                "from_address": None,
                "to_address": None,
            }

        entries.append({
            "application": app,
            "anchor": anchor,
            "chain": anchor_chain,
        })

    # --------------------
    # 5) Render
    # --------------------
    context = {
        "entries": entries,
        "page_obj": page_obj,
    }

    return render(request, "employer/blockchain_history.html", context)


import csv
from django.http import HttpResponse


import csv
from django.http import HttpResponse
from django.contrib import messages
import logging

from employerapp.models import Employer, JobPosting
from userapp.models import Resume, ResumeAnchor, JobApplication

logger = logging.getLogger(__name__)


def export_blockchain_history_csv(request):
    """
    SQL-ONLY CSV export of application blockchain history
    - JobApplication via ORM
    - Resume / ResumeAnchor via ORM
    - filtering & sorting in Python
    """

    # --------------------
    # Optional: limit to employer
    # --------------------
    employer_id = request.session.get("employer_id")
    employer = None

    if employer_id:
        employer = Employer.objects.filter(employer_id=employer_id).first()

    # --------------------
    # 1) Fetch applications (SQL)
    # --------------------
    try:
        qs = JobApplication.objects.select_related(
            "job", "user", "resume_obj"
        )

        if employer:
            job_ids = JobPosting.objects.filter(
                employer=employer
            ).values_list("pk", flat=True)
            qs = qs.filter(job_id__in=job_ids)

        applications = list(qs)

    except Exception:
        logger.exception("Failed to fetch JobApplication records for CSV export")
        applications = []

    # --------------------
    # 2) Sort by applied_at (newest first)
    # --------------------
    try:
        applications.sort(
            key=lambda a: a.applied_at or "",
            reverse=True
        )
    except Exception:
        logger.exception("Failed to sort applications for CSV export")

    # --------------------
    # 3) Build CSV response
    # --------------------
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        'attachment; filename="application_blockchain_history.csv"'
    )

    writer = csv.writer(response)

    writer.writerow([
        "application_id",
        "applicant_name",
        "job_title",
        "applied_at",
        "resume_obj_id",
        "snapshot_resume_tx_hash",
        "anchor_tx_hash",
        "anchor_block_number",
        "anchor_gas_used",
        "anchor_status",
        "anchor_block_timestamp",
        "anchor_error",
    ])

    # --------------------
    # 4) Write rows
    # --------------------
    for app in applications:
        resume_obj = app.resume_obj
        anchor = None
        anchor_data = None
        anchor_error = ""

        # --------------------
        # Fetch latest ResumeAnchor
        # --------------------
        if resume_obj:
            try:
                anchors = list(
                    ResumeAnchor.objects.filter(resume=resume_obj)
                )
                if anchors:
                    anchor = max(
                        anchors,
                        key=lambda x: x.created_at or 0
                    )
            except Exception:
                logger.exception(
                    "Failed to fetch ResumeAnchor for resume %s",
                    getattr(resume_obj, "pk", None)
                )

        # --------------------
        # Determine tx_hash
        # --------------------
        tx_hash = None
        if anchor and anchor.tx_hash:
            tx_hash = anchor.tx_hash
        elif app.resume_tx_hash:
            tx_hash = app.resume_tx_hash

        # --------------------
        # Fetch blockchain data
        # --------------------
        if tx_hash:
            try:
                anchor_data = fetch_tx_and_block(tx_hash)
                if isinstance(anchor_data, dict):
                    anchor_error = anchor_data.get("error", "") or ""
            except Exception:
                logger.exception("fetch_tx_and_block failed for tx %s", tx_hash)
                anchor_error = "fetch_failed"

        writer.writerow([
            str(app.pk),
            getattr(app.user, "user_name", "") or str(app.user),
            getattr(app.job, "title", ""),
            app.applied_at,
            getattr(resume_obj, "pk", "") if resume_obj else "",
            app.resume_tx_hash or "",
            tx_hash or "",
            (
                anchor_data.get("block", {}).get("number")
                if anchor_data and anchor_data.get("block")
                else ""
            ),
            (
                anchor_data.get("receipt", {}).get("gasUsed")
                if anchor_data and anchor_data.get("receipt")
                else ""
            ),
            (
                anchor_data.get("receipt", {}).get("status")
                if anchor_data and anchor_data.get("receipt")
                else ""
            ),
            (
                anchor_data.get("block", {}).get("timestamp")
                if anchor_data and anchor_data.get("block")
                else ""
            ),
            anchor_error,
        ])

    return response


# employerapp/views.py (update/replace the previous endpoint)
# employerapp/views.py  (replace previous endpoint with this)
import json
import hashlib
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.utils import timezone
from django.conf import settings
from django.db.models import Q


# adjust imports if your modules live elsewhere
from userapp.models import ResumeAnchor, Resume


# Optional helpers if you have them (prefer them for exact same hashing rules)
try:
    from userapp.utils.hash_helpers import compute_field_hashes, compute_overall_hash_from_field_hashes
    HAS_HASH_HELPERS = True
except Exception:
    HAS_HASH_HELPERS = False


def _normalize_hex(h):
    if not h:
        return None
    s = str(h).strip()
    s = s.lower()
    if s.startswith("0x"):
        s = s[2:]
    return s


def _sha256_hex_of_canonical(canonical_json: str):
    if not canonical_json:
        return None
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
# -----------------------------
# Resume canonical schema
# ⚠️ DO NOT CHANGE ORDER AFTER DEPLOYMENT
# -----------------------------
CANONICAL_RESUME_FIELDS = [
    "fullName",
    "title",
    "email",
    "phone",
    "location",
    "summary",

    "education",
    "experience",
    "projects",
    "skills",

    "languages",
    "certifications",
    "achievements",

    "linkedin",
    "github",
    "portfolio",
]


def _recompute_hash_from_canonical_json(canonical_json: str):
    if not canonical_json:
        return None

    if HAS_HASH_HELPERS:
        try:
            data = json.loads(canonical_json)
            fh = compute_field_hashes(
                data,
                CANONICAL_RESUME_FIELDS
            )
            return compute_overall_hash_from_field_hashes(fh)
        except Exception:
            pass

    return _sha256_hex_of_canonical(canonical_json)

def build_live_resume_canonical(resume):
    """
    ALWAYS derive live resume state from DB fields.
    Used for tamper detection.
    """
    if not resume:
        return {}

    data = {
        "fullName": resume.fullName,
        "title": getattr(resume, "title", None),
        "email": resume.email,
        "phone": resume.phone,
        "location": getattr(resume, "location", None),
        "summary": getattr(resume, "summary", None),

        "education": getattr(resume, "education", None),
        "experience": getattr(resume, "experience", None),
        "projects": getattr(resume, "projects", None),
        "skills": getattr(resume, "skills", None),

        "languages": getattr(resume, "languages", None),
        "certifications": getattr(resume, "certifications", None),
        "achievements": getattr(resume, "achievements", None),

        "linkedin": getattr(resume, "linkedin", None),
        "github": getattr(resume, "github", None),
        "portfolio": getattr(resume, "portfolio", None),
    }

    # strip nulls for deterministic hashing
    return {k: v for k, v in data.items() if v not in (None, "", [], {})}

def _get_resume_anchor_for_resume(resume_obj):
    """Return the most recent ResumeAnchor object for a Resume (or None)."""
    try:
        return resume_obj.anchors.order_by("-created_at").first()
    except Exception:
        # fallback: ResumeAnchor.filter(resume=resume_obj).order_by...
        try:
            return ResumeAnchor.objects.filter(resume=resume_obj).order_by("-created_at").first()
        except Exception:
            return None
from django.utils import timezone

def evaluate_application_verification(app: dict) -> dict:
    """
    Return a dict with detailed verification info for a single application (Mongo).
    Mirrors the defensive logic used in verify_resume_view.
    """

    # -------------------------
    # 1) Snapshot values on application (Mongo)
    # -------------------------
    snapshot_hash = app.get("resume_local_hash")
    snapshot_canonical = app.get("resume_canonical_json")

    # If snapshot hash is missing but canonical JSON exists → recompute
    recomputed_snapshot_hash = None
    if not snapshot_hash and snapshot_canonical:
        recomputed_snapshot_hash = _recompute_hash_from_canonical_json(
            snapshot_canonical
        )

    # -------------------------
    # 2) Resume-level fallbacks
    # -------------------------
    resume_obj = app.get("resume_obj")   # ORM Resume or None
    resume_hash_candidate = None
    resume_local_recomputed = None
    resume_verify_local = None

    if resume_obj:
        # Try Resume.verify_local()
        try:
            resume_verify_local = (
                resume_obj.verify_local()
                if hasattr(resume_obj, "verify_local")
                else None
            )
        except Exception:
            resume_verify_local = None

        # Prefer stored resume_hash
        resume_hash_candidate = getattr(resume_obj, "resume_hash", None)

        # Fallback: recompute from resume.canonical_json
        if not resume_hash_candidate and getattr(resume_obj, "canonical_json", None):
            resume_local_recomputed = _recompute_hash_from_canonical_json(
                resume_obj.canonical_json
            )
            if resume_local_recomputed:
                resume_hash_candidate = resume_local_recomputed

    # -------------------------
    # 3) Decide which local hash to use
    # Priority:
    #   application snapshot >
    #   recomputed snapshot >
    #   resume hash
    # -------------------------
    local_hash_raw = (
        snapshot_hash
        or recomputed_snapshot_hash
        or resume_hash_candidate
        or None
    )

    used_snapshot = bool(snapshot_hash or recomputed_snapshot_hash)

    # -------------------------
    # 4) Find on-chain anchor
    # -------------------------
    anchor_obj = None
    anchor_onchain_raw = None
    anchor_tx = None
    anchor_block = None

    if resume_obj:
        anchor_obj = _get_resume_anchor_for_resume(resume_obj)
        if anchor_obj:
            anchor_onchain_raw = getattr(anchor_obj, "onchain_hash", None)
            anchor_tx = getattr(anchor_obj, "tx_hash", None)
            anchor_block = getattr(anchor_obj, "block_number", None)

    # Fallback to application snapshot on-chain fields (Mongo)
    if not anchor_onchain_raw:
        anchor_onchain_raw = app.get("resume_onchain_hash")
        anchor_tx = anchor_tx or app.get("resume_tx_hash")
        anchor_block = anchor_block or app.get("resume_block_number")

    # If still no local hash but resume_verify_local exists
    if not local_hash_raw and resume_verify_local:
        local_hash_raw = resume_verify_local.get("recomputed_resume_hash")

    # -------------------------
    # 5) Normalize hashes
    # -------------------------
    norm_local = _normalize_hex(local_hash_raw) if local_hash_raw else None
    norm_anchor = _normalize_hex(anchor_onchain_raw) if anchor_onchain_raw else None

    # -------------------------
    # 6) Decide verification status
    # -------------------------
    if norm_local and norm_anchor:
        if norm_local == norm_anchor:
            status = "authentic"
            reason = "onchain == local"
        else:
            status = "tampered"
            reason = "onchain != local"
    else:
        status = "unknown"
        if not norm_local and not norm_anchor:
            reason = "missing both local and on-chain hashes"
        elif not norm_anchor:
            reason = "missing on-chain anchor"
        else:
            reason = "missing local hash"

    # -------------------------
    # 7) Application ID (Mongo-safe)
    # -------------------------
    app_id = str(app.get("_id") or app.get("application_id") or "")

    # -------------------------
    # 8) Return result (UNCHANGED SHAPE)
    # -------------------------
    return {
        "application_id": app_id,
        "status": status,
        "reason": reason,
        "used_snapshot": used_snapshot,
        "local_hash_raw": local_hash_raw,
        "local_hash_norm": norm_local,
        "anchor_onchain_raw": anchor_onchain_raw,
        "anchor_onchain_norm": norm_anchor,
        "tx_hash": anchor_tx,
        "block_number": anchor_block,
        "checked_at": timezone.now().isoformat(),
    }


from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.utils import timezone

from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.utils import timezone
import logging

from userapp.models import JobApplication

logger = logging.getLogger(__name__)


@require_GET
def application_verification_statuses(request):
    """
    JSON endpoint that returns verification info for a set of application ids.
    Accepts GET param `ids` as comma-separated strings.

    SQL-only version:
    - JobApplication via ORM
    - Resume / ResumeAnchor via ORM
    - Same response shape as Mongo version
    """

    ids_param = request.GET.get("ids", "")
    ids = [s.strip() for s in ids_param.split(",") if s.strip()] if ids_param else []

    matched_apps = []
    used_filter = None

    # -------------------------
    # 1) If ids provided → selective fetch
    # -------------------------
    if ids:
        try:
            matched_apps = list(
                JobApplication.objects.filter(pk__in=ids)
            )
            used_filter = "pk__in"
        except Exception:
            logger.exception("Failed to fetch JobApplication by ids")
            matched_apps = []
            used_filter = "pk__in_failed"

    # -------------------------
    # 2) If no ids → default recent set
    # -------------------------
    else:
        try:
            matched_apps = list(
                JobApplication.objects.all()
            )

            matched_apps.sort(
                key=lambda a: a.applied_at or "",
                reverse=True
            )

            matched_apps = matched_apps[:50]
            used_filter = "page_default"

        except Exception:
            logger.exception("Failed to load default recent applications")
            matched_apps = []
            used_filter = "page_default_failed"

    # -------------------------
    # 3) Evaluate verification statuses
    # -------------------------
    statuses = {}

    for app in matched_apps:
        try:
            resume = app.resume_obj

            if resume:
                info = evaluate_application_verification(resume, app)
            else:
                info = {
                    "application_id": str(app.pk),
                    "status": "unknown",
                    "reason": "resume not attached",
                    "checked_at": timezone.now().isoformat(),
                }

            statuses[str(app.pk)] = info

        except Exception:
            logger.exception(
                "Verification evaluation failed for application %s",
                getattr(app, "pk", None)
            )

            statuses[str(app.pk)] = {
                "application_id": str(app.pk),
                "status": "unknown",
                "reason": "internal error while evaluating",
                "checked_at": timezone.now().isoformat(),
            }

    # -------------------------
    # 4) JSON response (UNCHANGED SHAPE)
    # -------------------------
    return JsonResponse({
        "ok": True,
        "requested_ids": ids,
        "matched_count": len(matched_apps),
        "used_filter": used_filter,
        "statuses": statuses,
    })
