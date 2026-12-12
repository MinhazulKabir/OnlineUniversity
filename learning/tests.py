import logging
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .models import ContactMessage, SitePage
from .models import Department, Faculty
from . import views
from .forms import StaffAccountForm


class PublicPagesTests(TestCase):
    def test_about_page_uses_editable_site_content(self):
        page = SitePage.objects.get(slug=SitePage.Slug.ABOUT)
        page.title = "A university for curiosity"
        page.content_html = "<p>Explore new ideas.</p>"
        page.save()

        response = self.client.get(reverse("about_us"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A university for curiosity")
        self.assertContains(response, "Explore new ideas.")

    def test_contact_page_accepts_and_stores_a_message(self):
        response = self.client.post(reverse("contact_us"), {
            "first_name": "Amina",
            "last_name": "Rahman",
            "email": "amina@example.com",
            "message": "I have a question about enrollment.",
        })

        self.assertRedirects(response, reverse("contact_us"))
        self.assertTrue(ContactMessage.objects.filter(
            first_name="Amina", last_name="Rahman", email="amina@example.com",
            message="I have a question about enrollment.",
        ).exists())


class SiteContentManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            username="cms-admin", password="cms-password", role=User.Role.ADMIN,
        )

    def test_admin_can_edit_site_page_and_rich_text_is_sanitized(self):
        self.client.force_login(self.admin)

        response = self.client.post(reverse("site_page_edit", kwargs={"slug": "about"}), {
            "title": "Our university",
            "content_html": "<p>Learn with us.</p><script>alert('unsafe')</script>",
        })

        self.assertRedirects(response, reverse("site_page_management"))
        page = SitePage.objects.get(slug="about")
        self.assertEqual(page.title, "Our university")
        self.assertNotIn("<script", page.content_html.lower())
        self.assertContains(self.client.get(reverse("about_us")), "Learn with us.")

    def test_non_admin_cannot_manage_site_pages_or_contact_messages(self):
        User = get_user_model()
        dean = User.objects.create_user(
            username="cms-dean", password="cms-password", role=User.Role.DEAN,
        )
        self.client.force_login(dean)

        self.assertEqual(self.client.get(reverse("site_page_management")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contact_message_inbox")).status_code, 403)


class SafeErrorResponseTests(TestCase):
    @override_settings(DEBUG=False)
    def test_unexpected_database_error_uses_a_generic_500_page(self):
        self.client.raise_request_exception = False
        database_detail = "no such table: learning_sitepage"
        with self.assertLogs("django.request", level=logging.ERROR):
            with patch("learning.views.get_object_or_404", side_effect=OperationalError(database_detail)):
                response = self.client.get(reverse("about_us"))

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "Something went wrong", status_code=500)
        self.assertContains(response, "Get started", status_code=500)
        self.assertNotContains(response, database_detail, status_code=500)
        self.assertNotContains(response, "Traceback", status_code=500)

    @override_settings(DEBUG=False)
    def test_unknown_path_is_a_safe_404_with_security_headers(self):
        response = self.client.get("/there-is-no-page-here/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, "Explore", status_code=404)
        self.assertContains(response, "Get started", status_code=404)
        self.assertNotContains(response, "Traceback", status_code=404)
        self.assertIn("Content-Security-Policy", response)
        self.assertIn("X-Frame-Options", response)
        self.assertIn("default-src 'none'", response["Content-Security-Policy"])
        self.assertNotIn("'unsafe-inline'", response["Content-Security-Policy"].split("script-src ", 1)[1].split(";", 1)[0])

    def test_error_handler_does_not_include_exception_details(self):
        request = RequestFactory().get("/about/")
        response = views.server_error(request)

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "We could not load this page right now.", status_code=500)


class TeacherCourseSelectionTests(TestCase):
    def setUp(self):
        self.faculty = Faculty.objects.create(name="Science", slug="science")
        self.department = Department.objects.create(
            faculty=self.faculty, name="Physics", slug="physics", database_alias="test_physics",
        )

    def test_new_teacher_form_accepts_multiple_courses(self):
        form = StaffAccountForm(data={
            "username": "teacher-many-courses",
            "first_name": "Course Teacher",
            "email": "teacher@example.com",
            "role": "teacher",
            "password1": "Maple-River-482!Paper",
            "password2": "Maple-River-482!Paper",
            "teacher_course": ["3:12", "3:13"],
        }, allowed_roles=["teacher"], teacher_courses=[
            ("3:12", "Physics · PH 101 · Mechanics"),
            ("3:13", "Physics · PH 102 · Thermal Physics"),
        ])

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["teacher_course"], ["3:12", "3:13"])

    def test_teacher_edit_form_preselects_every_assigned_course(self):
        User = get_user_model()
        teacher = User.objects.create_user(
            username="teacher-edit-courses", password="test-password", role=User.Role.TEACHER,
        )
        form = views.AccountEditForm(
            instance=teacher,
            allowed_roles=[User.Role.TEACHER],
            teacher_courses=[("3:12", "Physics · PH 101"), ("3:13", "Physics · PH 102")],
            teacher_course_initial=["3:12", "3:13"],
        )

        self.assertEqual(form["teacher_course"].value(), ["3:12", "3:13"])

    def test_teacher_edit_saves_multiple_selected_courses(self):
        User = get_user_model()
        admin = User.objects.create_user(
            username="multi-course-admin", password="test-password", role=User.Role.ADMIN,
        )
        teacher = User.objects.create_user(
            username="teacher-role-change", password="test-password", role=User.Role.DEAN,
            faculty_id=self.faculty.id,
        )
        self.client.force_login(admin)
        data = {
            "username": teacher.username,
            "first_name": teacher.first_name,
            "last_name": teacher.last_name,
            "email": teacher.email,
            "role": User.Role.TEACHER,
            "teacher_course": [f"{self.department.id}:12", f"{self.department.id}:13"],
        }

        with patch("learning.views._teacher_course_choices", return_value=[
            (f"{self.department.id}:12", "Physics · PH 101"),
            (f"{self.department.id}:13", "Physics · PH 102"),
        ]), patch("learning.views._resolve_teacher_courses", return_value=(self.department, [12, 13], None)), \
                patch("learning.views._clear_teacher_courses"), patch("learning.views._assign_teacher_courses") as assign:
            response = self.client.post(reverse("account_edit", kwargs={"account_id": teacher.id}), data)

        self.assertRedirects(response, reverse("account_management"))
        teacher.refresh_from_db()
        self.assertEqual(teacher.role, User.Role.TEACHER)
        self.assertEqual(teacher.department_id, self.department.id)
        assign.assert_called_once_with(teacher.id, self.department, [12, 13])
