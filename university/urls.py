from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from learning import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.home, name="home"),
    path("about/", views.public_page, {"slug": "about"}, name="about_us"),
    path("contact/", views.public_page, {"slug": "contact"}, name="contact_us"),
    path("accounts/signup/", views.signup, name="signup"),
    path("management/", views.management_home, name="management_home"),
    path("management/admin/", views.role_panel, {"panel_role": "admin"}, name="admin_panel"),
    path("management/dean/", views.role_panel, {"panel_role": "dean"}, name="dean_panel"),
    path("management/department-head/", views.role_panel, {"panel_role": "depthead"}, name="depthead_panel"),
    path("management/faculties/", views.faculty_management, name="faculty_management"),
    path("management/faculties/<int:faculty_id>/edit/", views.faculty_edit, name="faculty_edit"),
    path("management/faculties/<int:faculty_id>/delete/", views.faculty_delete, name="faculty_delete"),
    path("management/departments/", views.department_management, name="department_management"),
    path("management/departments/<int:department_id>/edit/", views.department_edit, name="department_edit"),
    path("management/departments/<int:department_id>/delete/", views.department_delete, name="department_delete"),
    path("management/courses/", views.course_management, name="course_management"),
    path("management/site-pages/", views.site_page_management, name="site_page_management"),
    path("management/site-pages/<slug:slug>/edit/", views.site_page_edit, name="site_page_edit"),
    path("management/contact-messages/", views.contact_message_inbox, name="contact_message_inbox"),
    path("management/contact-messages/<int:message_id>/toggle-read/", views.contact_message_mark_read, name="contact_message_mark_read"),
    path("management/accounts/", views.account_management, name="account_management"),
    path("management/accounts/new/", views.account_create, name="account_create"),
    path("management/accounts/role/<slug:role_slug>/", views.account_role_list, name="account_role_list"),
    path("management/accounts/department/<int:department_id>/students/", views.department_students, name="department_students"),
    path("management/accounts/students/unassigned/", views.unassigned_student_list, name="unassigned_student_list"),
    path("management/accounts/<int:account_id>/edit/", views.account_edit, name="account_edit"),
    path("management/accounts/<int:account_id>/delete/", views.account_delete, name="account_delete"),
    path("management/accounts/<int:account_id>/assign-department/", views.assign_student, name="assign_student"),
    path("faculty/<slug:faculty_slug>/", views.faculty_departments, name="faculty_departments"),
    path("department/<slug:department_slug>/", views.department_home, name="department_home"),
    path("department/<slug:department_slug>/course/<int:course_id>/", views.course_detail, name="course_detail"),
    path("department/<slug:department_slug>/course/<int:course_id>/enroll/", views.enroll, name="enroll"),
    path("department/<slug:department_slug>/course/<int:course_id>/lesson/<int:lesson_id>/", views.lesson_detail, name="lesson_detail"),
    path("department/<slug:department_slug>/course/<int:course_id>/test/<int:test_number>/", views.class_test, name="class_test"),
    path("department/<slug:department_slug>/course/<int:course_id>/test/<int:test_number>/submissions/", views.test_submissions, name="test_submissions"),
    path("department/<slug:department_slug>/course/<int:course_id>/test/<int:test_number>/submission/<int:student_id>/file/<int:question_id>/", views.test_file, name="test_file"),
    path("department/<slug:department_slug>/teach/", views.staff_dashboard, name="staff_dashboard"),
    path("department/<slug:department_slug>/teach/course/new/", views.course_create, name="course_create"),
    path("department/<slug:department_slug>/teach/course/<int:course_id>/lesson/new/", views.lesson_create, name="lesson_create"),
    path("department/<slug:department_slug>/teach/course/<int:course_id>/test/new/", views.test_create, name="test_create"),
    path("accounts/", include("django.contrib.auth.urls")),
]
handler400 = "learning.views.bad_request"
handler403 = "learning.views.permission_denied"
handler404 = "learning.views.page_not_found"
handler500 = "learning.views.server_error"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
