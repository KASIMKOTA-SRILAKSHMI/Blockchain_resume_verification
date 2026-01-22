from django.db import models

# Create your models here.
from django.db import models
from mainapp.models import UserModel
from userapp.models import JobApplication
from django.db import models
from mainapp.models import Employer   # <-- your Employer model

class JobPosting(models.Model):
    employer = models.ForeignKey(
        Employer,
        on_delete=models.CASCADE,
        related_name='jobs'
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    location = models.CharField(max_length=100)

    employment_type = models.CharField(
        max_length=50,
        choices=[
            ('Full-Time','Full-Time'),
            ('Part-Time','Part-Time'),
            ('Internship','Internship'),
            ('Contract','Contract')
        ]
    )

    skills_required = models.TextField()
    experience_required = models.CharField(max_length=100, null=True, blank=True)
    education_required = models.CharField(max_length=200, null=True, blank=True)
    salary_range = models.CharField(max_length=50, null=True, blank=True)
    benefits = models.TextField(null=True, blank=True)
    blockchain_hash = models.CharField(max_length=256, null=True, blank=True)

    posted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    is_active = models.IntegerField(default=1)  # 1=true, 0=false


    def __str__(self):
        return f"{self.title} at {self.employer.company_name}"


from django.db import models
from mainapp.models import Employer
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

analyzer = SentimentIntensityAnalyzer()

class EmployerFeedback(models.Model):
    employer = models.ForeignKey(Employer, on_delete=models.CASCADE)
    rating = models.IntegerField()
    review = models.TextField()
    sentiment = models.CharField(
        max_length=20,
        default="Neutral",
        db_index=True
    )
  # Positive/Negative/Neutral
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        # Perform sentiment classification
        score = analyzer.polarity_scores(self.review)
        compound = score["compound"]

        if compound >= 0.05:
            self.sentiment = "Positive"
        elif compound <= -0.05:
            self.sentiment = "Negative"
        else:
            self.sentiment = "Neutral"

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.employer.user_name} - {self.sentiment}"
# employerapp/models.py

class VerificationResponse(models.Model):
    application = models.OneToOneField(
        JobApplication,
        on_delete=models.CASCADE,
        related_name="verification_response"
    )

    questions = models.JSONField(default=list)
    answers = models.JSONField(default=dict)

    submitted_at = models.DateTimeField(null=True, blank=True)

    def is_submitted(self):
        return bool(self.submitted_at)
