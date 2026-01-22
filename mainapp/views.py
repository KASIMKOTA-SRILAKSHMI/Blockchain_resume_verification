from django.shortcuts import render
from django.contrib import messages 
# Create your views here.
from .models import Contact_Us 
from .models import UserModel

from .models import Employer
def index(request):
    return render(request, 'index.html')
def about(request):
    return render(request, 'about.html')
def contact(req):
    if req.method == "POST":
        name = req.POST.get("Name")
        email = req.POST.get("Email")
        subject = req.POST.get("Subject")
        message = req.POST.get("Message")
        phone = req.POST.get("Phone")
        if not name or not email or not subject or not message or not phone:
            messages.warning(req, "Enter all the fields to continue")
            return render(req, 'contact.html')
        Contact_Us.objects.create(
            Full_Name=name, Email_Address=email, Subject=subject, Message=message, Phone=phone
        )
        messages.success(req, "Your message has been submitted successfully.")
    return render(req,"contact.html")
from django.shortcuts import render, redirect
from django.contrib import messages
from .models import UserModel
from django.core.files.storage import FileSystemStorage
from django.utils import timezone

def job_seeker_signup(request):
    if request.method == "POST":
        name = request.POST.get("name")
        email = request.POST.get("email")
        password = request.POST.get("password")
        address = request.POST.get("address")
        age = request.POST.get("age")
        contact = request.POST.get("contact")
        image = request.FILES.get("image")
        highest_qualification = request.POST.get("qualification")
        experience_type = request.POST.get("experience_type")
        skills = request.POST.get("skills")

        if UserModel.objects.filter(user_email=email).exists():
            messages.error(request, "Email already registered!")
            return redirect("job_seeker_signup")

        # Generate 4-digit OTP
        otp_number = random.randint(1000, 9999)

        # Send OTP via SMS
        sendSMS(name, otp_number, contact)

        # Save user with OTP pending & User_Status pending
        user = UserModel(
            user_name=name,
            user_email=email,
            user_password=password,
            user_address=address,
            user_age=age,
            user_contact=contact,
            user_role="job_seeker",
            user_image=image if image else None,
            highest_qualification=highest_qualification if highest_qualification else None,
            experience_type=experience_type if experience_type else None,
            skills=skills if skills else None,
            Otp_Num=otp_number,
            Otp_Status="pending",
            User_Status="pending"
        )
        user.save()

        # Save email in session to verify OTP later
        request.session["user_email"] = email
        messages.success(request, "Account created. Please verify OTP.")
        return redirect("otp")

    return render(request, "job_seeker_signup.html")

def employer_signup(request):
    if request.method == "POST":
        name = request.POST.get("name")
        email = request.POST.get("email")
        password = request.POST.get("password")
        address = request.POST.get("address")
        contact = request.POST.get("contact")
        company = request.POST.get("company")
        image = request.FILES.get("image")
        # ⭐ NEW: get uploaded recruiter ID proof
        id_proof = request.FILES.get("id_proof")

        if Employer.objects.filter(email=email).exists():
            messages.error(request, "Email already registered!")
            return redirect("employer_signup")

        # Generate 4-digit OTP
        otp_number = random.randint(1000, 9999)

        # Send OTP via SMS
        sendSMS(name, otp_number, contact)

        # Create Employer account
        employer = Employer(
            name=name,
            email=email,
            password=password,  # consider hashing with make_password()
            address=address,
            contact=contact,
            company_name=company,
            image=image if image else None,
            # ⭐ NEW: save id_proof if provided
            id_proof=id_proof if id_proof else None,
            otp_number=otp_number,
            otp_status="pending",
            user_status="pending"
        )
        employer.save()

        # Save session specifically for employer
        request.session["employer_email"] = email

        messages.success(request, "Account created. Please verify OTP.")
        # ✅ Redirect to the employer OTP view
        return redirect("employer_otp")

    return render(request, "employer_signup.html")

import random

def jobseeker_login(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")

        try:
            user = UserModel.objects.get(
                user_email=email,
                user_password=password,
                user_role="job_seeker"
            )
        except UserModel.DoesNotExist:
            messages.error(request, "Invalid email or password.")
            return redirect("jobseeker_login")

        if user.Otp_Status != "verified":
            messages.warning(request, "Please verify your OTP first.")
            return redirect("jobseeker_login")

        if user.User_Status != "approved":
            messages.warning(request, "Your account is pending admin approval. Please wait for admin to approve.")
            return redirect("jobseeker_login")

        # Update login info
        user.No_Of_Times_Login = (user.No_Of_Times_Login or 0) + 1
        user.Last_Login_Date = timezone.now().date()
        user.Last_Login_Time = timezone.now().time()
        user.save()

        request.session["user_id"] = user.user_id
        request.session["user_role"] = "job_seeker"
        # after setting session
        request.session["user_id"] = user.user_id
        request.session["user_role"] = "job_seeker"
        request.session.modified = True
        print("DEBUG: session after login:", dict(request.session.items()))
        messages.success(request, "Logged in as job seeker.")


        return redirect("jobseeker_dashboard")

    return render(request, "jobseeker_login.html")

def employer_login(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")

        try:
            # Fetch employer from Employer model
            employer = Employer.objects.get(email=email, password=password)
        except Employer.DoesNotExist:
            messages.error(request, "Invalid email or password.")
            return redirect("employer_login")

        if employer.otp_status != "verified":
            messages.warning(request, "Please verify your OTP first.")
            return redirect("employer_login")

        if employer.user_status != "approved":
            messages.warning(request, "Your account is pending admin approval.")
            return redirect("employer_login")

        # Update login info
        employer.no_of_times_login = (employer.no_of_times_login or 0) + 1
        employer.last_login_date = timezone.now().date()
        employer.last_login_time = timezone.now().time()
        employer.save()

        # Store necessary info in session
        request.session["employer_id"] = employer.employer_id
        request.session["employer_email"] = employer.email
        print("DEBUG: session after login:", dict(request.session.items()))
        messages.success(request, "Logged in as Employer.")
        request.session["just_logged_in"] = True


        return redirect("employer_dashboard")

    return render(request, "employer_login.html")
def admin_login(req):
    admin_name = "admin"
    admin_pwd = "admin"
    if req.method == "POST":
        admin_n = req.POST.get("username")
        admin_p = req.POST.get("password")
        if not admin_n or not admin_p:
            messages.warning(req, "Enter all the fields to continue")
            return render(req, 'admin-login.html')
        if admin_n == admin_name and admin_p == admin_pwd:
            
            messages.success(req, "You are logged in..")
            return redirect("admin_dashboard")
        else:
            messages.error(req, "You are trying to login with wrong details..")
            return redirect("admin_login")
    
 
    return render(req,"admin-login.html")

from django.shortcuts import render, redirect
from django.contrib import messages
from .models import UserModel   # ✅ import model properly
import ssl
import urllib.request
import urllib.parse



from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import UserModel, Employer

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import UserModel, Employer

import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import UserModel

logger = logging.getLogger(__name__)

def otp(request):
    # Only Job Seeker session
    user_email = request.session.get("user_email")
    if not user_email:
        messages.error(request, "Session expired. Please login again.")
        return redirect("jobseeker_login")

    user_obj = get_object_or_404(UserModel, user_email=user_email)
    role = "job_seeker"
    display_email = user_email

    if request.method == "POST":
        # 1) read posted OTP in a robust way (support combined field or four inputs)
        posted = (request.POST.get("otp_code") or "").strip()
        if not posted:
            posted = "".join([
                request.POST.get("otp1", "").strip(),
                request.POST.get("otp2", "").strip(),
                request.POST.get("otp3", "").strip(),
                request.POST.get("otp4", "").strip()
            ]).strip()

        logger.debug("OTP verify attempt: posted=%r session_email=%r", posted, user_email)

        if not posted.isdigit():
            messages.error(request, "Please enter all digits.")
            return render(request, "otp.html", {"role": role, "user_email": display_email})

        # 2) get DB OTP from any likely field name
        db_otp = None
        for field_name in ("otp_number", "Otp_Num", "OtpNum", "otpnum", "OtpNumber"):
            if hasattr(user_obj, field_name):
                db_otp = getattr(user_obj, field_name)
                logger.debug("Found OTP on user_obj.%s = %r", field_name, db_otp)
                break

        # If still None try older field names in lowercase variations
        if db_otp is None and hasattr(user_obj, "Otp_Num"):
            db_otp = getattr(user_obj, "Otp_Num")

        if db_otp is None:
            logger.debug("No OTP stored for user %s", user_email)
            messages.error(request, "No OTP stored. Please request a new code.")
            return render(request, "otp.html", {"role": role, "user_email": display_email})

        # Normalize to string for safe compare
        try:
            db_otp_str = str(int(db_otp)).zfill(len(posted))  # normalize numeric OTPs
        except Exception:
            db_otp_str = str(db_otp).strip()

        if posted == db_otp_str:
            # Mark as verified: set OTP status field(s) that exist
            if hasattr(user_obj, "otp_status"):
                setattr(user_obj, "otp_status", "verified")
            if hasattr(user_obj, "Otp_Status"):
                setattr(user_obj, "Otp_Status", "verified")

            # Optionally update user status to 'approved' or keep 'pending' as per flow
            if hasattr(user_obj, "User_Status"):
                setattr(user_obj, "User_Status", "pending")
            if hasattr(user_obj, "user_status"):
                setattr(user_obj, "user_status", "pending")

            # Save only existing fields to avoid errors
            save_fields = []
            for f in ("otp_status", "Otp_Status", "User_Status", "user_status"):
                if hasattr(user_obj, f):
                    save_fields.append(f)
            if save_fields:
                user_obj.save(update_fields=list(dict.fromkeys(save_fields)))
            else:
                # fallback to full save if no specific fields found
                user_obj.save()

            messages.success(request, "OTP verified! Please wait for admin approval.")
            return redirect("jobseeker_login")
        else:
            logger.debug("OTP mismatch: posted=%r db=%r", posted, db_otp)
            messages.error(request, "Invalid OTP. Try again.")

    # GET or failed POST falls through to render
    return render(request, "otp.html", {"role": role, "user_email": display_email})

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import Employer

def employer_otp(request):
    employer_email = request.session.get("employer_email")
    if not employer_email:
        messages.error(request, "Session expired. Please login again.")
        return redirect("employer_login")

    employer = get_object_or_404(Employer, email=employer_email)

    if request.method == "POST":
        otp_digits = "".join([
            request.POST.get("otp1", ""),
            request.POST.get("otp2", ""),
            request.POST.get("otp3", ""),
            request.POST.get("otp4", "")
        ])

        if otp_digits.isdigit():
            try:
                if int(otp_digits) == int(employer.otp_number):
                    employer.otp_status = "verified"
                    employer.save()
                    messages.success(request, "OTP verified! Please wait for admin approval.")
                    return redirect("employer_login")
                else:
                    messages.error(request, "Invalid OTP. Try again.")
            except (ValueError, TypeError):
                messages.error(request, "Invalid OTP. Try again.")
        else:
            messages.error(request, "Please enter all digits.")

    return render(request, "employer_otp.html", {"role": "employer"})


    

def sendSMS(user_name, otp, mobile):
    """
    Sends OTP via SMS to the given mobile number.
    Works for both Job Seekers and Employers.

    Args:
        user_name (str): Name of the user (Job Seeker or Employer)
        otp (int): OTP number
        mobile (str): Mobile number to send OTP
    """
    if not mobile:
        # Skip sending if mobile not provided
        return False

    message = (
        f"Hello {user_name}, your OTP for account activation is {otp}. "
        "This message is generated from https://www.codebook.in server. Thank you"
    )

    data = urllib.parse.urlencode({
        "username": "Codebook",
        "apikey": "6876b58478ee6ece5fad",
        "mobile": mobile,
        "message": message,
        "senderid": "CODEBK",
    })
    data = data.encode("utf-8")

    # Disable SSL verification
    context = ssl._create_unverified_context()
    request_obj = urllib.request.Request("https://smslogin.co/v3/api.php?")
    try:
        response = urllib.request.urlopen(request_obj, data, context=context)
        return response.read()
    except Exception as e:
        print("SMS sending failed:", e)
        return False