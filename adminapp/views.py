from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from userapp.models import UserModel
from mainapp.models import Employer

# ----------------------------
# Admin Dashboard
# ----------------------------
def admin_dashboard(request):
    # Job Seeker stats
    pending_js_count = UserModel.objects.filter(User_Status="pending").count()
    total_js = UserModel.objects.count()

    # Employer stats
    pending_emp_count = Employer.objects.filter(user_status="pending", otp_status="verified").count()
    total_emp = Employer.objects.count()

    return render(request, "admin_dashboard.html", {
        "pending_js_count": pending_js_count,
        "total_js": total_js,
        "pending_emp_count": pending_emp_count,
        "total_emp": total_emp,
    })


# ----------------------------
# Job Seekers Views
# ----------------------------
from django.core.paginator import Paginator

def admin_jobseekers(request):
    all_js = UserModel.objects.all().order_by("-pk")

    paginator = Paginator(all_js, 7)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "admin_jobseekers.html",
        {
            "all_js": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
        }
    )


def admin_jobseekers_pending(request):
    pending_js = UserModel.objects.filter(
        User_Status="pending"
    ).order_by("-pk")

    paginator = Paginator(pending_js, 7)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "admin_jobseekers_pending.html",
        {
            "pending_js": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
        }
    )

def admin_approve_js(request, user_id):
    user = get_object_or_404(UserModel, pk=user_id)
    user.User_Status = "approved"
    user.save()
    messages.success(request, f"Job Seeker {user.user_name} approved successfully.")
    return redirect(request.META.get('HTTP_REFERER', 'admin_dashboard'))

def admin_reject_js(request, user_id):
    user = get_object_or_404(UserModel, pk=user_id)
    user.User_Status = "rejected"
    user.save()
    messages.success(request, f"Job Seeker {user.user_name} rejected successfully.")
    return redirect(request.META.get('HTTP_REFERER', 'admin_dashboard'))


# ----------------------------
# Employer Views
# ----------------------------
def admin_employers(request):
    all_emp = Employer.objects.all().order_by("-pk")

    paginator = Paginator(all_emp, 7)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "admin_employers.html",
        {
            "all_emp": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
        }
    )


def admin_employers_pending(request):
    pending_emp = Employer.objects.filter(
        user_status="pending",
        otp_status="verified"
    ).order_by("-pk")

    paginator = Paginator(pending_emp, 7)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "admin_employers_pending.html",
        {
            "pending_emp": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
        }
    )

def admin_approve_emp(request, employer_id):
    emp = get_object_or_404(Employer, pk=employer_id)
    emp.user_status = "approved"
    emp.save()
    messages.success(request, f"Employer {emp.name} approved successfully.")
    return redirect(request.META.get('HTTP_REFERER', 'admin_dashboard'))

def admin_reject_emp(request, employer_id):
    emp = get_object_or_404(Employer, pk=employer_id)
    emp.user_status = "rejected"
    emp.save()
    messages.success(request, f"Employer {emp.name} rejected successfully.")
    return redirect(request.META.get('HTTP_REFERER', 'admin_dashboard'))
# admin_views.py

from django.shortcuts import render
from userapp.models import Feedback
from employerapp.models import Employer, EmployerFeedback

def admin_js_feedback(request):
    feedbacks = Feedback.objects.select_related("Reviewer").order_by("-datetime")

    # ---- Pagination Added ----
    paginator = Paginator(feedbacks, 7)   # show 10 feedback entries per page
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    # ---------------------------

    context = {
        "feedbacks": page_obj,   # paginated queryset
        "page_obj": page_obj,    # for pagination UI
        "paginator": paginator,
    }
    return render(request, "admin_js_feedback.html", context)

def admin_emp_feedback(request):
    feedbacks = EmployerFeedback.objects.select_related("employer").order_by("-created_at")

    # ---- Pagination Added ----
    paginator = Paginator(feedbacks, 7)   # show 10 feedback records per page
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    # ---------------------------

    context = {
        "feedbacks": page_obj,   # paginated list
        "page_obj": page_obj,    # for pagination UI
        "paginator": paginator,
    }
    return render(request, "admin_emp_feedback.html", context)
# ----------------------------
# Admin Logout
# ----------------------------
def adminlogout(request):
    messages.info(request, "You are logged out.")
    return redirect("admin_login")
