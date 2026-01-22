"""blockchain_resume URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/3.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static

from mainapp import views as mainapp_views
from userapp import views as user_views
from adminapp import views as admin_views
from employerapp import views as employer_views
from aiapp import views as ai_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', mainapp_views.index, name="index"),
    path('index', mainapp_views.index, name="index"),
    path('about/', mainapp_views.about, name='about'),
    path('contact/', mainapp_views.contact, name="contact"),
    path("jobseeker-signup/", mainapp_views.job_seeker_signup, name="jobseeker_signup"),
    path("employer-signup/", mainapp_views.employer_signup, name="employer_signup"),
    path("jobseeker-login/", mainapp_views.jobseeker_login, name="jobseeker_login"),
    path("employer-login/", mainapp_views.employer_login, name="employer_login"),
    path('admin-login', mainapp_views.admin_login, name="admin_login"),
    path('otp', mainapp_views.otp, name="otp"),
    path('employer-otp/', mainapp_views.employer_otp, name='employer_otp'),

    # ADMIN URLS
    path("admin-dashboard/", admin_views.admin_dashboard, name="admin_dashboard"),
    path("admin-jobseekers/", admin_views.admin_jobseekers, name="admin_jobseekers"),
    path("admin-jobseekers-pending/", admin_views.admin_jobseekers_pending, name="admin_jobseekers_pending"),
    path("admin-employers/", admin_views.admin_employers, name="admin_employers"),
    path("admin-employers-pending/", admin_views.admin_employers_pending, name="admin_employers_pending"),

    # Job Seekers approval/reject
    path("admin-approve-js/<int:user_id>/", admin_views.admin_approve_js, name="admin_approve_js"),
    path("admin-reject-js/<int:user_id>/", admin_views.admin_reject_js, name="admin_reject_js"),

    # Employers approval/reject
    path("admin-approve-emp/<int:employer_id>/", admin_views.admin_approve_emp, name="admin_approve_emp"),
    path("admin-reject-emp/<int:employer_id>/", admin_views.admin_reject_emp, name="admin_reject_emp"),

    # Feedback
    path("feedback/jobseekers/", admin_views.admin_js_feedback, name="admin_js_feedback"),
    path("feedback/employers/", admin_views.admin_emp_feedback, name="admin_emp_feedback"),

    path('admin-logout', admin_views.adminlogout, name='adminlogout'),

    # Job Seekers
    path("jobseeker-dashboard/", user_views.jobseeker_dashboard, name="jobseeker_dashboard"),
    path("jobseeker-profile/", user_views.jobseeker_profile, name="jobseeker_profile"),
    path("create-resume/", user_views.create_resume, name="create_resume"),
    path("ai/has-key/", ai_views.has_ai_key, name="has_ai_key"),
    path("ai/save-key/", ai_views.ai_save_key, name="ai_save_key"),


    # urls.py
path('resume/<uuid:resume_id>/new-version/', user_views.clone_resume_as_new_version, name='clone_resume_version'),
# userapp/urls.py
path(
    "uploaded-resume/<int:resume_id>/anchor/",
    user_views.anchor_uploaded_resume_view,
    name="anchor_uploaded_resume"
),
path(
    "uploaded-resume/<int:resume_id>/verify/",
    user_views.verify_uploaded_resume_view,
    name="verify_uploaded_resume"
),
path(
        "uploaded-resume/<int:resume_id>/",
        user_views.view_uploaded_resume,
        name="view_uploaded_resume"
    ),

    path("feedback/", user_views.feedback_view, name="feedback"),
    path("my-resume/", user_views.my_resume, name="my_resume"),
    path("upload-resume/", user_views.upload_resume, name="upload_resume"),
    path("view-resume/<uuid:resume_id>/", user_views.view_resume, name="view_resume"),
    path("verify-resume/<uuid:resume_id>/", user_views.verify_resume, name="verify_resume"),
    path('edit-resume/<uuid:resume_id>/', user_views.edit_resume, name='edit_resume'),
    path('blockchain-status/<uuid:resume_id>/', user_views.blockchain_status, name='blockchain_status'),
     path('browse-jobs/', user_views.browse_jobs, name='browse_jobs'),
    path('apply-job/<int:job_id>/', user_views.apply_job, name='apply_job'),
    path('my-applications/', user_views.my_applications, name='my_applications'),
    path('download-resume/<uuid:resume_id>/', user_views.download_resume, name='download_resume'),
    path("resume/pdf/<uuid:resume_id>/", user_views.resume_pdf, name="resume_pdf"),
    
    path("candidate-readiness/<str:application_id>/",user_views.candidate_readiness_view,name="candidate_readiness"),

    path("resume-view/<str:application_id>/", user_views.resume_iframe_view, name="resume_iframe_view"),
    path("verification/submit/<str:app_id>/", user_views.submit_verification, name="submit_verification"),
    path("employer/application/<str:application_id>/generate-questions/",user_views.generate_verification_questions_for_app,name="generate_verification_questions_for_app"),
   path(
    "employer/uploaded-resume/<int:uploaded_id>/verify/",
    employer_views.employer_verify_uploaded_resume,
    name="employer_verify_uploaded_resume"
),


    # path('resume-view-by-path/<path:resume_path>/', user_views.resume_iframe_by_path, name='resume_iframe_by_path'),
    path("job/<int:job_id>/", user_views.job_detail, name="job_detail"),

     # aiapp/urls.py
    path("settings/", user_views.ai_settings_view, name="ai_settings"),

    path("employer/settings/", employer_views.employer_ai_settings, name="employer_ai_settings"),

    path("edit-profile/", user_views.edit_profile, name="edit_profile"),
    path("user-logout/", user_views.userlogout, name="userlogout"),

    # Employers
    path("employer-dashboard/", employer_views.employer_dashboard, name="employer_dashboard"),
    path("employer-profile/", employer_views.employer_profile, name="employer_profile"),
    path("employer-job-postings/", employer_views.employer_job_postings, name="employer_job_postings"),
    path("employer-add-job/", employer_views.employer_add_job, name="employer_add_job"),
    path("employer-edit-job/<int:id>/", employer_views.employer_edit_job, name="employer_edit_job"),
    path("employer-delete-job/<int:id>/", employer_views.employer_delete_job, name="employer_delete_job"),
    path("employer-feedback/", employer_views.employer_feedback, name="employer_feedback"),
    path("employer-logout/", employer_views.employer_logout, name="employer_logout"),
    path("employer-edit-profile/", employer_views.employer_edit_profile, name="employer_edit_profile"),
    path("applications/", employer_views.employer_applications, name="employer_applications"),
    path("applications/update/<str:app_id>/", employer_views.update_application_status, name="update_application_status"),
    path("applications/status/", employer_views.application_status_view, name="application_status_view"),
    path("applications/status/pending/", employer_views.pending_applications, name="pending_applications"),
path("applications/status/accepted/", employer_views.accepted_applications, name="accepted_applications"),
path("applications/status/rejected/", employer_views.rejected_applications, name="rejected_applications"),
path("applications/status/shortlisted/", employer_views.shortlisted_applications, name="shortlisted_applications"),
path("resume/verify/<uuid:resume_id>/", employer_views.verify_resume_view, name="verify_resumes"),
# path("resume/verify/<str:app_id>/", employer_views.verify_resume_view, name="verify_resumes"),



path('blockchain/history/', employer_views.application_blockchain_history, name='application_blockchain_history'),
path('blockchain/history/export-csv/', employer_views.export_blockchain_history_csv, name='export_blockchain_history_csv'),
 path('blockchain/history/statuses/', employer_views.application_verification_statuses, name='application_verification_statuses'),

  path("ai/job-match/<uuid:resume_id>/<uuid:job_id>/", ai_views.ai_job_match_view, name="generate_job_match_uuid"),
  path("ai/job-match/<uuid:resume_id>/<int:job_id>/",  ai_views.ai_job_match_view, name="generate_job_match"),
  path(
    "ai/job-match/<int:resume_id>/<int:job_id>/",
    ai_views.ai_job_match_view,
    name="generate_job_match_uploaded"
),
  path("user/my-resumes/json/", ai_views.my_resumes_json, name="my_resumes_json"),
 
  path("ai-match/<str:application_id>/", employer_views.employer_ai_match_view, name="employer_job_match"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

