from django.db import models
from mainapp.models import UserModel
# Create your models here.
from bson import ObjectId
def generate_object_id():
    return str(ObjectId())

class Feedback(models.Model):
    Feed_id = models.AutoField(primary_key=True)
    Rating = models.CharField(max_length=100, null=True)
    Review = models.CharField(max_length=225, null=True)
    Sentiment = models.CharField(max_length=100, null=True)
    Reviewer = models.ForeignKey(UserModel, on_delete=models.CASCADE, null=True)
    datetime = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "feedback_details"
# resumes/models.py



# resumes/models.py (cleaned & simplified)
import json
import uuid
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError

# adjust these imports to your project layout
from mainapp.models import UserModel
# keep using your existing helper module for hashing
from userapp.utils.hash_helpers import (
    compute_field_hashes,
    compute_overall_hash_from_field_hashes,
)

# -------------------------
# Resume model
# -------------------------
import json
import uuid
from django.db import models
from django.utils import timezone

from mainapp.models import UserModel
from userapp.utils.hash_helpers import (
    compute_field_hashes,
    compute_overall_hash_from_field_hashes,
)

class Resume(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(UserModel, on_delete=models.CASCADE, related_name="resumes")
    file = models.FileField(
        upload_to="resumes/",
        null=True,
        blank=True
    )
    # ---- core fields ----
    fullName = models.CharField(max_length=255)
    title = models.CharField(max_length=255, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=50, blank=True)
    location = models.CharField(max_length=255, blank=True)
    summary = models.TextField(blank=True)

    # ---- JSON content (KEEP AS PYTHON OBJECTS ONLY) ----
    education = models.JSONField(default=list, blank=True)
    experience = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)
    languages = models.JSONField(default=list, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    achievements = models.JSONField(default=list, blank=True)

    linkedin = models.URLField(blank=True, null=True)
    github = models.URLField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # ---- versioning ----
    group_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    version = models.IntegerField(default=1)
    is_latest = models.BooleanField(default=True, db_index=True)

    # ---- integrity ----
    canonical_json = models.JSONField(blank=True, null=True)   # ✅ WAS TextField
    field_hashes = models.JSONField(blank=True, null=True)
    resume_hash = models.CharField(max_length=128, blank=True, null=True)
    local_hash = models.CharField(max_length=128, blank=True, null=True)

    # ---- blockchain ----
    onchain_hash = models.CharField(max_length=128, blank=True, null=True)
    tx_hash = models.CharField(max_length=255, blank=True, null=True)
    block_number = models.BigIntegerField(blank=True, null=True)
    block_hash = models.CharField(max_length=255, blank=True, null=True)
    block_timestamp = models.DateTimeField(blank=True, null=True)
    tx_receipt = models.JSONField(blank=True, null=True)
    verified_on_chain = models.BooleanField(default=False)
    from_address = models.CharField(max_length=42, blank=True, null=True)
    to_address = models.CharField(max_length=42, blank=True, null=True)
    nonce = models.BigIntegerField(null=True, blank=True)
    gas_used = models.BigIntegerField(null=True, blank=True)
    gas_limit = models.BigIntegerField(null=True, blank=True)
    block_timestamp = models.DateTimeField(null=True, blank=True)

    # ---------------- HASHING ----------------

    def fields_to_hash(self):
        return [
            "fullName", "title", "email", "phone", "location", "summary",
            "education", "experience", "projects", "skills",
            "languages", "certifications", "achievements",
            "linkedin", "github",
        ]

    def to_canonical_data(self):
        return {
            "fullName": self.fullName,
            "title": self.title or "",
            "email": self.email,
            "phone": self.phone or "",
            "location": self.location or "",
            "summary": self.summary or "",
            "education": self.education or [],
            "experience": self.experience or [],
            "projects": self.projects or [],
            "skills": self.skills or [],
            "languages": self.languages or [],
            "certifications": self.certifications or [],
            "achievements": self.achievements or [],
            "linkedin": self.linkedin or "",
            "github": self.github or "",
        }

    def recompute_hashes(self):
        data = self.to_canonical_data()
        fh = compute_field_hashes(data, self.fields_to_hash())
        overall = compute_overall_hash_from_field_hashes(fh)

        self.field_hashes = fh
        self.resume_hash = overall
        self.local_hash = overall
        self.canonical_json = data     # ✅ NO json.dumps

    def save(self, *args, **kwargs):
        self.recompute_hashes()
        super().save(*args, **kwargs)

    # ---------------- VERSIONING ----------------

    def mark_as_latest(self):
        others = list(
            Resume.objects.filter(
                group_id=self.group_id,
                is_latest=True
            ).exclude(pk=self.pk).order_by()
        )
        for r in others:
            r.is_latest = False
            super(Resume, r).save()

        if not self.is_latest:
            self.is_latest = True
            super().save()

# -------------------------
# JobApplication model (snapshot behavior)
# -------------------------
# jobseeker/models.py
# userapp/models.py



# resumes/models.py (append)
class ResumeAnchor(models.Model):
    id = models.BigAutoField(primary_key=True)
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='anchors')
    tx_hash = models.CharField(max_length=255)
    onchain_hash = models.CharField(max_length=128, blank=True, null=True)
    block_number = models.BigIntegerField(blank=True, null=True)
    block_timestamp = models.DateTimeField(blank=True, null=True)
    receipt = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    block_hash = models.CharField(max_length=255, blank=True, null=True)
    gas_used = models.BigIntegerField(blank=True, null=True)
    gas_limit = models.BigIntegerField(blank=True, null=True)

    from_address = models.CharField(max_length=255, blank=True, null=True)
    to_address = models.CharField(max_length=255, blank=True, null=True)


    class Meta:
        indexes = [models.Index(fields=['resume']), models.Index(fields=['tx_hash'])]
        ordering = ['-created_at']

    def __str__(self):
        return f"Anchor {self.tx_hash} for resume {self.resume_id}"
class JobApplication(models.Model):
    job = models.ForeignKey(
        'employerapp.JobPosting',
        on_delete=models.CASCADE
    )

    # ✅ FIXED: NO lambda
    _id = models.CharField(
        primary_key=True,
        max_length=24,
        default=generate_object_id,
        editable=False
    )

    user = models.ForeignKey(UserModel, on_delete=models.CASCADE)

    full_name = models.CharField(max_length=255)
    email = models.EmailField()
    age = models.IntegerField(null=True, blank=True)
    phone = models.CharField(max_length=30, null=True, blank=True)

    resume = models.FileField(upload_to='applications/', null=True, blank=True)
    resume_obj = models.ForeignKey(
        Resume,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='applications'
    )
    uploaded_resume = models.ForeignKey("UploadedResume", null=True,blank=True,on_delete=models.SET_NULL,related_name="job_applications")

    # -------- SNAPSHOT (IMMUTABLE) --------
    resume_canonical_json = models.JSONField(null=True, blank=True, editable=False)
    resume_local_hash = models.CharField(max_length=128, null=True, blank=True, editable=False)
    resume_onchain_hash = models.CharField(max_length=128, null=True, blank=True, editable=False)
    resume_tx_hash = models.CharField(max_length=128, null=True, blank=True, editable=False)
    snapshot_created_at = models.DateTimeField(auto_now_add=True, editable=False)
    ai_trust_explanation = models.TextField(blank=True, null=True)
    ai_trust_score = models.IntegerField(null=True, blank=True)
    ai_generated_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=50, default="Pending")
    applied_at = models.DateTimeField(auto_now_add=True)
    ai_eligibility_score = models.IntegerField(null=True, blank=True)
    ai_verdict = models.CharField(max_length=50, null=True, blank=True)
    ai_strengths = models.JSONField(null=True, blank=True)
    ai_gaps = models.JSONField(null=True, blank=True)
    ai_explanation = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "job_applications"
        ordering = ["-applied_at"]

    @property
    def application_id(self):
        return self._id

    def __str__(self):
        return f"{self.full_name} - {self.job.title}"

    def save(self, *args, **kwargs):
        is_create = self._state.adding

        if is_create and self.resume_obj:
            resume = self.resume_obj
            if hasattr(resume, "recompute_hashes"):
                resume.recompute_hashes()

            self.resume_canonical_json = resume.canonical_json
            self.resume_local_hash = resume.local_hash or resume.resume_hash
            self.resume_onchain_hash = resume.onchain_hash
            self.resume_tx_hash = resume.tx_hash

        if not is_create:
            orig = JobApplication.objects.filter(pk=self.pk).first()
            if orig:
                immutable_fields = (
                    "resume_canonical_json",
                    "resume_local_hash",
                    "resume_onchain_hash",
                    "resume_tx_hash",
                    "snapshot_created_at",
                )
                for f in immutable_fields:
                    if getattr(orig, f) != getattr(self, f):
                        raise ValidationError(
                            f"Immutable field '{f}' cannot be changed after creation."
                        )

        super().save(*args, **kwargs)
from django.db import models
from django.utils import timezone
from mainapp.models import UserModel   # your custom user model

class Notification(models.Model):
    user = models.ForeignKey(
        UserModel,
        on_delete=models.CASCADE,
        related_name="notifications"
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    link = models.CharField(max_length=255, blank=True, null=True)

    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.user.email} - {self.title}"
from django.db import models
from django.utils import timezone
from userapp.models import UserModel


class UploadedResume(models.Model):
    """
    Stores user-uploaded resume files (PDF/DOC),
    anchors them on blockchain, and supports verification.
    """

    # -------------------------
    # Ownership
    # -------------------------
    user = models.ForeignKey(
        UserModel,
        on_delete=models.CASCADE,
        related_name="uploaded_resumes"
    )

    # -------------------------
    # File info
    # -------------------------
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to="uploaded_resumes/")
    file_size = models.BigIntegerField()
    uploaded_at = models.DateTimeField(default=timezone.now)
    metadata_hash = models.CharField(max_length=66, blank=True, null=True)
    # -------------------------
    # Hashing & Blockchain
    # -------------------------
    local_hash = models.CharField(
        max_length=66,
        blank=True,
        null=True,
        help_text="SHA-256 hash of uploaded file"
    )

    onchain_hash = models.CharField(
        max_length=66,
        blank=True,
        null=True,
        help_text="Hash stored on blockchain"
    )

    tx_hash = models.CharField(
        max_length=66,
        blank=True,
        null=True,
        help_text="Blockchain transaction hash"
    )

    chain_name = models.CharField(
        max_length=32,
        blank=True,
        null=True,
        help_text="Blockchain network name"
    )

    is_anchored = models.BooleanField(default=False)
    block_number = models.BigIntegerField(null=True, blank=True)
    gas_used = models.BigIntegerField(null=True, blank=True)
    gas_limit = models.BigIntegerField(null=True, blank=True)
    # -------------------------
    # Status
    # -------------------------
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["uploaded_at"]),
        ]

    def __str__(self):
        return f"{self.original_filename} (user={self.user_id})"
