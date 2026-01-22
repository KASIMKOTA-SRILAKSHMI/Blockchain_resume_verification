# userapp/utils/resume_text.py
def build_created_resume_text(resume):
    """
    Converts CREATED resume object to plain text for AI
    Handles list[str], list[dict], nested structures safely
    """
    if not resume:
        return ""

    parts = []

    if getattr(resume, "fullName", None):
        parts.append(f"Name: {resume.fullName}")

    if getattr(resume, "title", None):
        parts.append(f"Title: {resume.title}")

    # ---------- SKILLS ----------
    skills = getattr(resume, "skills", None)
    if skills:
        skill_names = []
        for s in skills:
            if isinstance(s, str):
                skill_names.append(s)
            elif isinstance(s, dict):
                # common patterns
                skill_names.append(
                    s.get("name") or s.get("skill") or str(s)
                )
        if skill_names:
            parts.append("Skills: " + ", ".join(skill_names))

    # ---------- EXPERIENCE ----------
    experience = getattr(resume, "experience", None)
    if experience:
        parts.append("Experience:")
        for exp in experience:
            if isinstance(exp, str):
                parts.append(f"- {exp}")
            elif isinstance(exp, dict):
                role = exp.get("role") or exp.get("title") or ""
                company = exp.get("company") or ""
                years = exp.get("years") or ""
                line = " ".join(p for p in [role, company, years] if p)
                parts.append(f"- {line}")

    # ---------- EDUCATION ----------
    education = getattr(resume, "education", None)
    if education:
        parts.append("Education:")
        for edu in education:
            if isinstance(edu, str):
                parts.append(f"- {edu}")
            elif isinstance(edu, dict):
                degree = edu.get("degree") or ""
                institute = edu.get("institute") or edu.get("college") or ""
                year = edu.get("year") or ""
                line = " ".join(p for p in [degree, institute, year] if p)
                parts.append(f"- {line}")

    return "\n".join(parts)



from userapp.utils.pdf_text import extract_text_from_pdf

def build_uploaded_resume_text(uploaded_resume):
    """
    Build text for AI from uploaded PDF resume
    """
    pdf_text = extract_text_from_pdf(uploaded_resume.file)

    if not pdf_text.strip():
        return (
            f"Uploaded Resume: {uploaded_resume.original_filename}\n"
            "NOTE: Resume content could not be extracted from the PDF."
        )

    return f"""
Uploaded Resume: {uploaded_resume.original_filename}

Resume Content:
{pdf_text}
"""


def get_resume_text_for_application(input_obj):
    """
    Supports:
    - JobApplication
    - dict with { resume_type, resume }
    """

    # ------------------------------
    # CASE 1: JobApplication
    # ------------------------------
    if hasattr(input_obj, "resume_obj") or hasattr(input_obj, "uploaded_resume"):
        application = input_obj

        if application.resume_obj:
            return build_created_resume_text(application.resume_obj)

        if application.uploaded_resume:
            return build_uploaded_resume_text(application.uploaded_resume)

        return "Resume not found."

    # ------------------------------
    # CASE 2: Dict input (AI match)
    # ------------------------------
    if isinstance(input_obj, dict):
        resume_type = input_obj.get("resume_type")
        resume = input_obj.get("resume")

        if resume_type == "created":
            return build_created_resume_text(resume)

        if resume_type == "uploaded":
            return build_uploaded_resume_text(resume)

        return "Invalid resume input."

    return "Unsupported resume format."


# from employerapp.views import build_resume_text
# def get_resume_text_for_ai(application):
#     """
#     Unified resume text for AI.
#     Supports:
#     - Created resumes (structured)
#     - Uploaded resumes (file-based metadata / extracted text)
#     """

#     # ✅ CREATED RESUME (BEST QUALITY)
#     if application.resume_obj:
#         return build_resume_text(application.resume_obj)

#     # ✅ UPLOADED RESUME (FILE-BASED)
#     if application.uploaded_resume:
#         uploaded = application.uploaded_resume

#         return f"""
# Uploaded Resume (File-Based)

# Filename: {uploaded.original_filename}
# File size: {uploaded.file_size} bytes
# Uploaded at: {uploaded.uploaded_at}

# NOTE:
# This resume was uploaded as a file.
# Text extraction is limited.
# AI evaluation is approximate.
# """

#     return None

# def get_resume_text_for_application(application):
#     """
#     Returns AI-safe resume text for both:
#     - Created resumes
#     - Uploaded resumes
#     """

#     # ✅ Created resume (structured)
#     if application.resume_obj:
#         return build_resume_text(application.resume_obj)

#     # ✅ Uploaded resume (file-based)
#     if application.uploaded_resume:
#         uploaded = application.uploaded_resume
#         return f"""
# UPLOADED RESUME (FILE-BASED)

# Filename: {uploaded.original_filename}
# File Size: {uploaded.file_size} bytes
# Uploaded At: {uploaded.uploaded_at}
# Blockchain Anchored: {uploaded.is_anchored}
# Network: {uploaded.chain_name or "—"}

# NOTE:
# This resume was uploaded as a file.
# No structured fields are available.
# Evaluation is approximate.
# """

#     return None