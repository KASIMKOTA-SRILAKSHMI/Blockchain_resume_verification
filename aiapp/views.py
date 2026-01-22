# aiapp/views.py
import json
import logging
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from userapp.models import UploadedResume
from userapp.utils.resume_text import get_resume_text_for_application

from userapp.models import Resume
from employerapp.models import JobPosting

from .gemini_helpers import call_gemini_generate

logger = logging.getLogger(__name__)
def build_resume_text(resume: Resume) -> str:
    parts = []

    if resume.title:
        parts.append(resume.title)

    if getattr(resume, "summary", None):
        parts.append(resume.summary)

    if getattr(resume, "skills", None):
        parts.append("Skills: " + ", ".join(_normalize_skills_from_field(resume.skills)))

    if getattr(resume, "education", None):
        parts.append("Education: " + json.dumps(resume.education))

    if getattr(resume, "experience", None):
        parts.append("Experience: " + json.dumps(resume.experience))

    if getattr(resume, "projects", None):
        parts.append("Projects: " + json.dumps(resume.projects))

    return "\n".join(parts)
def classify_gemini_error(exc: Exception) -> str | None:
    msg = str(exc).lower()
    if "quota" in msg or "exceeded" in msg or "billing" in msg:
        return "quota_exceeded"
    if "invalid" in msg or "api key" in msg or "permission" in msg:
        return "invalid"
    return None

def build_job_text(job: JobPosting) -> str:
    parts = []

    if job.title:
        parts.append(job.title)

    if job.description:
        parts.append(job.description)

    if job.skills_required:
        parts.append("Skills required: " + job.skills_required)

    if job.experience_required:
        parts.append("Experience required: " + job.experience_required)

    if job.education_required:
        parts.append("Education required: " + job.education_required)

    if job.employment_type:
        parts.append("Employment type: " + job.employment_type)

    if job.location:
        parts.append("Location: " + job.location)

    if job.benefits:
        parts.append("Benefits: " + job.benefits)

    if job.salary_range:
        parts.append("Salary: " + job.salary_range)

    return "\n".join(parts)


def _normalize_skills_from_field(value):
    """
    Accepts list, list-of-dicts, comma string, or None and returns cleaned list of lowercase skills.
    """
    if not value:
        return []
    # if list/tuple, handle elements that might be strings or dicts
    if isinstance(value, (list, tuple)):
        out = []
        for el in value:
            if not el:
                continue
            if isinstance(el, (str, int, float)):
                s = str(el).strip()
                if s:
                    out.append(s.lower())
            elif isinstance(el, dict):
                # prefer fields named 'name', 'skill', 'title'
                s = el.get('name') or el.get('skill') or el.get('title') or el.get('value')
                if s:
                    out.append(str(s).strip().lower())
                else:
                    # fallback to the first stringy value
                    for v in el.values():
                        if isinstance(v, (str, int, float)) and str(v).strip():
                            out.append(str(v).strip().lower())
                            break
            else:
                s = str(el).strip()
                if s:
                    out.append(s.lower())
        return [s for s in out if s]
    # if a string, split on common separators
    s = str(value).strip()
    parts = []
    for sep in [',', ';', '|', '\n']:
        if sep in s:
            parts = [p.strip() for p in s.split(sep) if p.strip()]
            break
    if not parts:
        parts = [s]
    return [p.lower() for p in parts if p]


import re

def tokenize(text: str):
    words = re.findall(r"[a-zA-Z]{2,}", text.lower())
    stopwords = {
        "and","or","the","to","in","for","with","on","of",
        "a","an","is","are","this","that","as","by"
    }
    return set(w for w in words if w not in stopwords)


def full_local_match(resume: Resume, job: JobPosting):
    resume_text = build_resume_text(resume)
    job_text = build_job_text(job)

    resume_tokens = tokenize(resume_text)
    job_tokens = tokenize(job_text)

    matched = sorted(resume_tokens & job_tokens)
    missing = sorted(job_tokens - resume_tokens)

    score = int((len(matched) / max(len(job_tokens), 1)) * 100)

    explain = (
        f"Resume matched {len(matched)} keywords from job requirements "
        f"out of {len(job_tokens)} total job keywords."
    )

    return {
        "ok": True,
        "score": score,
        "result": {
            "matched_skills": matched[:25],
            "missing_skills": missing[:25],
            "explain": explain
        },
        "explain": explain
    }
def extract_skill_matches(resume, job):
    resume_skills = set(_normalize_skills_from_field(resume.skills))
    job_skills = set(_normalize_skills_from_field(job.skills_required))
    return {
        "matched": sorted(resume_skills & job_skills),
        "missing": sorted(job_skills - resume_skills),
    }
from aiapp.utils.key import get_effective_gemini_key
@require_http_methods(["POST"])
def ai_job_match_view(request, resume_id, job_id):
    """
    POST /ai/job-match/<resume_id>/<job_id>/
    Returns JSON shape expected by front-end.
    """

    user_id = request.session.get("user_id") or (
        request.user.id
        if getattr(request, "user", None) and request.user.is_authenticated
        else None
    )

    if not user_id:
        return JsonResponse(
            {"ok": False, "error": "Authentication required."},
            status=403
        )

    job = get_object_or_404(JobPosting, pk=job_id)

    resume = None
    resume_type = None

    # Try CREATED resume first
    resume = Resume.objects.filter(id=resume_id).first()
    if resume:
        resume_type = "created"
    else:
        uploaded = UploadedResume.objects.filter(id=resume_id).first()
        if uploaded:
            resume = uploaded
            resume_type = "uploaded"

    if not resume:
        return JsonResponse(
            {"ok": False, "error": "Resume not found."},
            status=404
        )


    # ------------------ ownership check ------------------
    resume_owner_id = (
        resume.owner_id if resume_type == "created"
        else resume.user_id
    )

    if str(resume_owner_id) != str(user_id):
        return JsonResponse(
            {"ok": False, "error": "Unauthorized resume access."},
            status=403
        )


    # ===================== CHECK CACHED RESULT =====================
    from aiapp.models import AIJobMatchResult

    if resume_type == "created":
        cached = AIJobMatchResult.objects.filter(
            user_id=user_id,
            resume=resume,
            job=job
        ).first()
    else:
        cached = AIJobMatchResult.objects.filter(
            user_id=user_id,
            job=job,
            source="uploaded"
        ).first()


    if cached:
        return JsonResponse({
            "ok": True,
            "score": cached.score,
            "result": {
                "matched_skills": cached.matched_skills,
                "missing_skills": cached.missing_skills,
                "explain": cached.explain,
            },
            "explain": cached.explain,
            "cached": True,
        })
    # ===============================================================
    resume_text = get_resume_text_for_application({
        "resume_type": resume_type,
        "resume": resume,
        })

    prompt = (
        "You are an ATS system that evaluates how well a resume matches a job.\n\n"
        f"RESUME:\n{resume_text}\n\n"
        f"JOB POSTING:\n{build_job_text(job)}\n\n"
        "Return JSON ONLY in this format:\n"
        '{ "score": <0-100>, "matched_skills": [], "missing_skills": [], "explain": "" }'
    )

    # 🔐 ONLY user key (no global fallback)
    gemini_api_key = get_effective_gemini_key(user_id=user_id)
    gemini_model = getattr(settings, "GEMINI_MODEL", None)

    # ------------------ AI PATH ------------------
    if gemini_api_key and gemini_model:
        try:
            ai_text = call_gemini_generate(
                prompt,
                api_key=gemini_api_key,
                model_name=gemini_model
            )

            try:
                parsed = json.loads(ai_text)

                if "score" in parsed:
                    result_block = parsed.get("result", parsed)

                    res = {
                        "ok": True,
                        "score": parsed.get("score", 0),
                        "result": {
                            "matched_skills": result_block.get("matched_skills", []),
                            "missing_skills": result_block.get("missing_skills", []),
                            "explain": result_block.get("explain", ""),
                        },
                        "explain": result_block.get("explain", ""),
                    }

                    # ---------- normalize skills if empty ----------
                    if not res["result"]["matched_skills"]:
                        resume_skills = set(
                            _normalize_skills_from_field(
                                getattr(resume, "skills", None)
                            )
                        )
                        job_skills = set(
                            _normalize_skills_from_field(
                                getattr(job, "skills_required", None)
                            )
                        )
                        res["result"]["matched_skills"] = sorted(
                            resume_skills & job_skills
                        )
                        res["result"]["missing_skills"] = sorted(
                            job_skills - resume_skills
                        )

                    # ---------- STORE AI RESULT ----------
                    if resume_type == "created":
                        AIJobMatchResult.objects.update_or_create(
                            user_id=user_id,
                            resume=resume,
                            job=job,
                            defaults={
                                "score": res["score"],
                                "matched_skills": res["result"]["matched_skills"],
                                "missing_skills": res["result"]["missing_skills"],
                                "explain": res["result"]["explain"],
                                "source": "ai",
                            }
                        )
                    else:
                        AIJobMatchResult.objects.update_or_create(
                            user_id=user_id,
                            job=job,
                            defaults={
                                "score": res["score"],
                                "matched_skills": res["result"]["matched_skills"],
                                "missing_skills": res["result"]["missing_skills"],
                                "explain": res["result"]["explain"],
                                "source": "uploaded",
                            }
                        )


                    return JsonResponse(res)

            except Exception:
                parsed_fallback = _parse_simple_ai_text(ai_text)
                if parsed_fallback:
                    return JsonResponse({"ok": True, **parsed_fallback})

            logger.warning(
                "AI response not parseable; falling back to local match."
            )

        except Exception as e:
            logger.exception("Gemini call failed: %s", e)

            # 🔥 mark user key status (NO fallback call)
            reason = classify_gemini_error(e)
            if reason:
                from aiapp.models import UserAISettings
                UserAISettings.objects.filter(
                    user_id=user_id
                ).update(status=reason)

    # ------------------ LOCAL FALLBACK ONLY ------------------
    local = full_local_match(resume, job)

    AIJobMatchResult.objects.update_or_create(
        user_id=user_id,
        resume=resume,
        job=job,
        defaults={
            "score": local["score"],
            "matched_skills": local["result"]["matched_skills"],
            "missing_skills": local["result"]["missing_skills"],
            "explain": local["explain"],
            "source": "local",
        }
    )

    return JsonResponse(local)


# def ai_job_match_view(request, resume_id, job_id):
#     """
#     POST /ai/job-match/<resume_id>/<job_id>/
#     Returns JSON shape expected by front-end.
#     """
#     user_id = request.session.get("user_id") or  (
#         request.user.id if getattr(request, "user", None) and request.user.is_authenticated else None
#     )
#     if not user_id:
#         return JsonResponse({"ok": False, "error": "Authentication required."}, status=403)

#     try:
#         resume = get_object_or_404(Resume, id=resume_id)
#         job = get_object_or_404(JobPosting, pk=job_id)
#     except Exception as e:
#         logger.exception("Resume or Job not found: %s", e)
#         return JsonResponse({"ok": False, "error": "Resume or Job not found."}, status=404)

#     try:
#         resume_owner_id = getattr(resume, "owner_id", None) or getattr(resume.owner, "id", None)
#         if resume_owner_id and str(resume_owner_id) != str(user_id):
#             return JsonResponse({"ok": False, "error": "Unauthorized resume access."}, status=403)
#     except Exception:
#         logger.debug("Owner check failed; continuing cautiously", exc_info=True)

#     prompt = (
#         "You are an ATS system that evaluates how well a resume matches a job.\n\n"
#         f"RESUME:\n{build_resume_text(resume)}\n\n"
#         f"JOB POSTING:\n{build_job_text(job)}\n\n"
#         "Return JSON ONLY in this format:\n"
#         '{ "score": <0-100>, "matched_skills": [], "missing_skills": [], "explain": "" }'
#     )

#     gemini_api_key = get_effective_gemini_key(user_id)
#     gemini_model = getattr(settings, "GEMINI_MODEL", None)
#     print(get_effective_gemini_key(1))
#     print(get_effective_gemini_key(9999))
#     # should return settings.GEMINI_API_KEY
#     # should return real Gemini key (string)

#     if gemini_api_key and gemini_model:
#         try:
#             ai_text = call_gemini_generate(
#                 prompt, api_key=gemini_api_key, model_name=gemini_model
#             )

#             try:
#                 parsed = json.loads(ai_text)

#                 if "score" in parsed and ("matched_skills" in parsed or "result" in parsed):

#                     if "result" in parsed and isinstance(parsed["result"], dict):
#                         res = {
#                             "ok": True,
#                             "score": parsed.get("score", 0),
#                             "result": {
#                                 "matched_skills": parsed["result"].get(
#                                     "matched_skills", parsed.get("matched_skills", [])
#                                 ),
#                                 "missing_skills": parsed["result"].get(
#                                     "missing_skills", parsed.get("missing_skills", [])
#                                 ),
#                                 "explain": parsed["result"].get(
#                                     "explain", parsed.get("explain", "")
#                                 ),
#                             },
#                             "explain": parsed.get(
#                                 "explain", parsed.get("result", {}).get("explain", "")
#                             ),
#                         }

#                         matched = res["result"]["matched_skills"]
#                         missing = res["result"]["missing_skills"]

#                         if not matched:
#                             resume_skills = set(
#                                 _normalize_skills_from_field(getattr(resume, "skills", None))
#                             )
#                             job_skills = set(
#                                 _normalize_skills_from_field(getattr(job, "skills_required", None))
#                             )
#                             res["result"]["matched_skills"] = sorted(resume_skills & job_skills)
#                             res["result"]["missing_skills"] = sorted(job_skills - resume_skills)

#                         return JsonResponse(res)

#                     else:
#                         res = {
#                             "ok": True,
#                             "score": parsed.get("score", 0),
#                             "result": {
#                                 "matched_skills": parsed.get("matched_skills", []),
#                                 "missing_skills": parsed.get("missing_skills", []),
#                                 "explain": parsed.get("explain", "")
#                             },
#                             "explain": parsed.get("explain", "")
#                         }

#                         if not res["result"]["matched_skills"]:
#                             skills = extract_skill_matches(resume, job)
#                             res["result"]["matched_skills"] = skills["matched"]
#                             res["result"]["missing_skills"] = skills["missing"]

#                         matched = res["result"]["matched_skills"]
#                         missing = res["result"]["missing_skills"]

#                         if not matched:
#                             resume_skills = set(
#                                 _normalize_skills_from_field(getattr(resume, "skills", None))
#                             )
#                             job_skills = set(
#                                 _normalize_skills_from_field(getattr(job, "skills_required", None))
#                             )

#                             res["result"]["matched_skills"] = sorted(resume_skills & job_skills)
#                             res["result"]["missing_skills"] = sorted(job_skills - resume_skills)

#                         return JsonResponse(res)

#             except Exception:
#                 parsed_fallback = _parse_simple_ai_text(ai_text)
#                 if parsed_fallback:
#                     return JsonResponse({"ok": True, **parsed_fallback})

#             logger.warning(
#                 "AI response couldn't be parsed reliably; falling back to local match."
#             )
#             return JsonResponse(full_local_match(resume, job))

#         except Exception as e:
#             logger.exception("Gemini call failed: %s", e)

#             reason = classify_gemini_error(e)

#             if reason:
#                 from aiapp.models import UserAISettings

#                 UserAISettings.objects.filter(user_id=user_id).update(
#                     status=reason
#                 )

#                 logger.warning(
#                     "User AI key marked as %s (user_id=%s)", reason, user_id
#                 )

#                 fallback_key = getattr(settings, "GEMINI_API_KEY", None)
#                 if fallback_key:
#                     try:
#                         ai_text = call_gemini_generate(
#                             prompt,
#                             api_key=fallback_key,
#                             model_name=gemini_model
#                         )

#                         parsed = json.loads(ai_text)
#                         return JsonResponse({
#                             "ok": True,
#                             "score": parsed.get("score", 0),
#                             "result": {
#                                 "matched_skills": parsed.get("matched_skills", []),
#                                 "missing_skills": parsed.get("missing_skills", []),
#                                 "explain": parsed.get("explain", "")
#                             },
#                             "explain": parsed.get("explain", "")
#                         })

#                     except Exception:
#                         logger.exception("Fallback Gemini key also failed")

#             return JsonResponse(full_local_match(resume, job))


def _parse_simple_ai_text(text):
    """
    Heuristic parser to extract score, matched, missing, explanation from freeform model text.
    """
    if not text:
        return None

    text = text.strip()
    explain = text
    score = 0
    matched = []
    missing = []

    # 1️⃣ Try JSON extraction (non-greedy)
    try:
        jmatch = re.search(r'(\{.*?\})', text, flags=re.S)
        if jmatch:
            parsed = json.loads(jmatch.group(1))
            return parsed
    except Exception:
        pass

    # 2️⃣ Line-based heuristics
    try:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

        for ln in lines:
            l = ln.lower()

            # score
            if l.startswith("score"):
                nums = re.findall(r'\d+', ln)
                if nums:
                    score = min(int(nums[0]), 100)

            # matched skills
            if l.startswith("matched"):
                parts = ln.split(":", 1)
                if len(parts) > 1:
                    matched = _normalize_skills_from_field(parts[1])

            # missing skills
            if l.startswith("missing"):
                parts = ln.split(":", 1)
                if len(parts) > 1:
                    missing = _normalize_skills_from_field(parts[1])

        return {
            "score": score,
            "result": {
                "matched_skills": matched,
                "missing_skills": missing,
                "explain": explain
            }
        }

    except Exception:
        return None


# small endpoint to list resumes for the modal (used by frontend)
# def my_resumes_json(request):
#     user_id = request.session.get("user_id")
#     if not user_id:
#         return JsonResponse({"error": "not_authenticated"}, status=401)

#     qs = (
#         Resume.objects
#         .filter(owner_id=user_id)
#         .order_by("-version")
#         .values("id", "fullName", "email", "version", "title")
#     )

#     data = []
#     for r in qs:
#         data.append({
#             "id": str(r["id"]),
#             "fullName": r["fullName"],
#             "email": r.get("email"),
#             "version": r.get("version", 1),
#             "title": r.get("title") or "Untitled Resume"
#         })

#     return JsonResponse({"resumes": data})

from django.http import JsonResponse
from userapp.models import Resume, UploadedResume

def my_resumes_json(request):
    user_id = request.session.get("user_id")
    if not user_id:
        return JsonResponse({"error": "not_authenticated"}, status=401)

    data = []

    # -------------------------
    # 1️⃣ CREATED RESUMES
    # -------------------------
    created_qs = (
        Resume.objects
        .filter(owner_id=user_id)
        .order_by("-version")
        .values("id", "fullName", "email", "version", "title")
    )

    for r in created_qs:
        data.append({
            "id": str(r["id"]),
            "type": "created",                # 🔑 important
            "fullName": r["fullName"],
            "email": r.get("email"),
            "version": r.get("version", 1),
            "title": r.get("title") or "Untitled Resume",
        })

    # -------------------------
    # 2️⃣ UPLOADED RESUMES
    # -------------------------
    uploaded_qs = (
        UploadedResume.objects
        .filter(user_id=user_id, is_active=True)
        .order_by("-uploaded_at")
        .values(
            "id",
            "original_filename",
            "file_size",
            "uploaded_at",
            "is_anchored"
        )
    )

    for u in uploaded_qs:
        data.append({
            "id": str(u["id"]),
            "type": "uploaded",               # 🔑 important
            "fullName": None,
            "email": None,
            "version": None,
            "title": u["original_filename"],
            "file_size": u["file_size"],
            "anchored": u["is_anchored"],
            "uploaded_at": u["uploaded_at"].isoformat() if u["uploaded_at"] else None,
        })

    return JsonResponse({"resumes": data})

# yourapp/views.py
# yourapp/views.py
# aiapp/services.py (new file — clean separation)
from django.views.decorators.http import require_POST

from django.http import JsonResponse
from aiapp.models import UserAISettings

# def has_ai_key(request):
#     user_id = request.session.get("user_id")

#     # employer fallback
#     if not user_id:
#         user_id = request.session.get("employer_id")

#     if not user_id:
#         return JsonResponse({"has_key": False})

#     return JsonResponse({
#         "has_key": UserAISettings.objects.filter(
#             user_id=user_id,
#             encrypted_gemini_key__isnull=False
#         ).exclude(encrypted_gemini_key="").exists()
#     })
def has_ai_key(request):
    user_id = request.session.get("user_id")
    employer_id = request.session.get("employer_id")

    if user_id:
        has_key = UserAISettings.objects.filter(
            user_id=user_id,
            encrypted_gemini_key__isnull=False
        ).exclude(encrypted_gemini_key="").exists()

    elif employer_id:
        has_key = UserAISettings.objects.filter(
            employer_id=employer_id,
            encrypted_gemini_key__isnull=False
        ).exclude(encrypted_gemini_key="").exists()

    else:
        has_key = False

    return JsonResponse({"has_key": has_key})


from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
import json

from aiapp.models import UserAISettings
#   # whatever you use

# @require_POST
# def ai_save_key(request):
#     try:
#         user_id = request.session.get("user_id")
#         if not user_id:
#             return JsonResponse({"success": False, "error": "Not authenticated"}, status=403)

#         data = json.loads(request.body)
#         api_key = data.get("api_key")

#         if not api_key:
#             return JsonResponse({"success": False, "error": "Empty key"}, status=400)

#         encrypted_value = encrypt_value(api_key)
       
#         UserAISettings.objects.update_or_create(
#             user_id=user_id,
#             defaults={
#                 "encrypted_gemini_key": encrypted_value
#             }
#          )
         
#         return JsonResponse({"success": True})

#     except Exception as e:
#         print("❌ SAVE AI KEY ERROR:", e)
#         print("✅ AI KEY SAVED for user:", user_id)

#         return JsonResponse({"success": False, "error": "Server error"}, status=500)
# @require_POST
# def ai_save_key(request):
#     try:
#         # ✅ SUPPORT BOTH JOBSEEKER & EMPLOYER
#         user_id = (
#             request.session.get("user_id")
#             or request.session.get("employer_id")
#         )

#         if not user_id:
#             return JsonResponse(
#                 {"success": False, "error": "Not authenticated"},
#                 status=403
#             )

#         data = json.loads(request.body)
#         api_key = data.get("api_key")

#         if not api_key:
#             return JsonResponse(
#                 {"success": False, "error": "Empty key"},
#                 status=400
#             )

#         encrypted_value = encrypt_value(api_key)

#         UserAISettings.objects.update_or_create(
#             user_id=user_id,
#             defaults={
#                 "encrypted_gemini_key": encrypted_value,
#                 "status": "active"   # ✅ reset status on update
#             }
#         )

#         return JsonResponse({"success": True})

#     except Exception as e:
#         print("❌ SAVE AI KEY ERROR:", e)
#         print("❌ FAILED TO SAVE AI KEY")

#         return JsonResponse(
#             {"success": False, "error": "Server error"},
#             status=500
#         )
@require_POST
def ai_save_key(request):
    try:
        data = json.loads(request.body)
        api_key = data.get("api_key")

        if not api_key:
            return JsonResponse(
                {"success": False, "error": "Empty key"},
                status=400
            )

        encrypted_value = encrypt_value(api_key)

        # -------------------------------
        # JOB SEEKER
        # -------------------------------
        user_id = request.session.get("user_id")
        if user_id:
            UserAISettings.objects.update_or_create(
                user_id=user_id,
                defaults={
                    "encrypted_gemini_key": encrypted_value,
                    "status": "active"
                }
            )
            return JsonResponse({"success": True})

        # -------------------------------
        # EMPLOYER
        # -------------------------------
        employer_id = request.session.get("employer_id")
        if employer_id:
            UserAISettings.objects.update_or_create(
                employer_id=employer_id,   # ⚠️ requires employer FK
                defaults={
                    "encrypted_gemini_key": encrypted_value,
                    "status": "active"
                }
            )
            return JsonResponse({"success": True})

        return JsonResponse(
            {"success": False, "error": "Not authenticated"},
            status=403
        )

    except Exception as e:
        print("❌ SAVE AI KEY ERROR:", e)
        return JsonResponse(
            {"success": False, "error": "Server error"},
            status=500
        )

from cryptography.fernet import Fernet
from django.conf import settings

fernet = Fernet(settings.AI_KEY_SECRET)

def encrypt_value(key: str) -> str:
    return fernet.encrypt(key.encode()).decode()

def decrypt_value(enc: str) -> str:
    return fernet.decrypt(enc.encode()).decode()



from aiapp.models import UserAISettings
from django.conf import settings


# from django.conf import settings
# from aiapp.models import UserAISettings
# import logging

# logger = logging.getLogger(__name__)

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
