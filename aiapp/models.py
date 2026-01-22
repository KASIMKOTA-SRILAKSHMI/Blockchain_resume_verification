from django.db import models

# Create your models here.
from django.db import models
from django.conf import settings
import uuid

class AIResult(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    owner = models.ForeignKey(settings.AUTH_USER_MODEL,
                              on_delete=models.SET_NULL,
                              null=True, blank=True)

    kind = models.CharField(max_length=50)  # "job_match"
    reference_model = models.CharField(max_length=50, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)

    input_snapshot = models.JSONField(blank=True, null=True)
    result = models.JSONField(blank=True, null=True)

    score = models.FloatField(null=True, blank=True)  # match %
    completed = models.BooleanField(default=False)
    error = models.TextField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


# userapp/models.py

from django.db import models
from userapp.models import JobApplication

class CandidateReadinessAssessment(models.Model):
    application = models.OneToOneField(
        JobApplication,
        on_delete=models.CASCADE,
        related_name="readiness_assessment"
    )

    score = models.PositiveIntegerField(default=0)
    resume_risks = models.JSONField(default=list) 
    verdict = models.CharField(max_length=50)

    strengths = models.JSONField(default=list)
    gaps = models.JSONField(default=list)

    explanation = models.TextField()

    source = models.CharField(
        max_length=20,
        default="AI"  # AI / FALLBACK
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Readiness {self.score}% for App {self.application_id}"
from django.db import models
from mainapp.models import UserModel,Employer
from cryptography.fernet import Fernet
from userapp.models import Resume
from employerapp.models import JobPosting
class UserAISettings(models.Model):
    user = models.OneToOneField(
        UserModel,
        null=True, 
        on_delete=models.CASCADE,
        related_name="ai_settings"
    )
    employer = models.ForeignKey(
        Employer,
        null=True,
        blank=True,
        on_delete=models.CASCADE
    )
    status = models.CharField(
        max_length=20,
        default="active",   # active | quota_exceeded | invalid
    )
    encrypted_gemini_key = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def has_key(self):
        return bool(self.encrypted_gemini_key)

    def set_key(self, raw_key):
        f = Fernet(settings.FIELD_ENCRYPTION_KEY)
        self.encrypted_gemini_key = f.encrypt(raw_key.encode()).decode()

    def get_key(self):
        f = Fernet(settings.FIELD_ENCRYPTION_KEY)
        return f.decrypt(self.encrypted_gemini_key.encode()).decode()
class AIJobMatchResult(models.Model):
    user_id = models.IntegerField(db_index=True)
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE)
    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE)

    score = models.IntegerField()
    matched_skills = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    explain = models.TextField()

    source = models.CharField(
        max_length=20,
        default="ai",  # ai | fallback | local
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user_id", "resume", "job")
