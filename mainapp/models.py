from django.db import models

# Create your models here.
from django.db import models

# Create your models here.
from django.db import models

# Create your models here.
class UserModel(models.Model):
    user_id = models.AutoField(primary_key=True)
    user_name = models.CharField(help_text="user_name", max_length=50)
    user_age = models.IntegerField(null=True)
    user_email = models.EmailField(help_text="user_email")
    user_password = models.CharField(help_text="user_password", max_length=50)
    user_address = models.TextField(help_text="user_address", max_length=100)
    user_subject = models.TextField(help_text="user_subject", max_length=100, default="ok")
    user_contact = models.CharField(help_text="user_contact", max_length=15, null=True)
    user_image = models.ImageField(upload_to="profilepic/", null=True)

    # NEW FIELD → differentiates job seeker / employer
    user_role = models.CharField(
        max_length=20,
        choices=(("job_seeker", "Job Seeker"), ("employer", "Employer")),
        default="job_seeker"
    )
    highest_qualification = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Highest qualification"
    )

    experience_type = models.CharField(
        max_length=20,
        choices=(("Fresher", "Fresher"), ("Experienced", "Experienced")),
        null=True,
        blank=True,
        help_text="Fresher or Experienced"
    )

    skills = models.TextField(
        max_length=500,
        null=True,
        blank=True,
        help_text="Comma separated skills"
    )
    Date_Time = models.DateTimeField(auto_now=True, null=True)
    User_Status = models.TextField(default="pending", max_length=50, null=True)
    Otp_Num = models.IntegerField(null=True)
    Otp_Status = models.TextField(default="pending", max_length=60, null=True)
    Last_Login_Time = models.TimeField(null=True)
    Last_Login_Date = models.DateField(auto_now_add=True, null=True)
    No_Of_Times_Login = models.IntegerField(default=0, null=True)
    Message = models.TextField(max_length=250, null=True)

    prediction_count = models.IntegerField(default=0, null=True)

    class Meta:
        db_table = "user_details"
from django.db import models

class Employer(models.Model):
    employer_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128)  # consider hashing
    address = models.TextField(null=True, blank=True)
    contact = models.CharField(max_length=15, null=True, blank=True)
    company_name = models.CharField(max_length=100)
    image = models.ImageField(upload_to="profilepic/", null=True, blank=True)
    id_proof = models.FileField(upload_to="id_proofs/", null=True, blank=True)


    # OTP & status fields
    otp_number = models.IntegerField(null=True, blank=True)
    otp_status = models.CharField(max_length=20, default="pending")
    user_status = models.CharField(max_length=20, default="pending")

    # Login info
    last_login_time = models.TimeField(null=True, blank=True)
    last_login_date = models.DateField(auto_now_add=True, null=True)
    no_of_times_login = models.IntegerField(default=0, null=True)

    def __str__(self):
        return f"{self.name} ({self.company_name})"

class Contact_Us(models.Model):
    Full_Name = models.CharField(help_text="Full_name", max_length=50)
    Email_Address = models.EmailField(help_text="Email")
    Subject = models.CharField(help_text="Subject", max_length=50)
    Message = models.CharField(help_text="Message", max_length=50)
    Phone = models.CharField(help_text="Phone", max_length=12)

    class Meta:
        db_table = "Contact_Us"