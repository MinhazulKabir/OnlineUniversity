import logging
import shutil
from functools import wraps
from pathlib import Path

import bleach
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.core.files.storage import FileSystemStorage
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.db import DatabaseError, connections, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .database import configure_department_database, use_department_database
from .forms import (AccountEditForm, ClassTestForm, ContactMessageForm, CourseForm, DepartmentEditForm,
                    DepartmentForm, FacultyForm, LessonForm, LessonQuestionFormSet,
                    SitePageForm, StaffAccountForm, StudentDepartmentForm, StudentSignupForm,
                    TestQuestionFormSet)
from .models import (ClassTest, ContactMessage, Course, Department, Enrollment, Faculty, Lesson,
                     LessonAttempt, LessonCompletion, LessonQuestion, SitePage, TestQuestion,
                     TestSubmission, User)

logger = logging.getLogger("learning")
ALLOWED_TAGS = set(bleach.sanitizer.ALLOWED_TAGS) | {"p", "h1", "h2", "h3", "u", "s", "ol", "ul", "li", "blockquote", "pre", "br", "hr", "span", "div"}
ALLOWED_ATTRIBUTES = {"a": ["href", "title", "target", "rel"], "ol": ["start"], "li": ["class"]}


def _clean_rich_text(value):
    cleaned = bleach.clean(value or "", tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                           protocols={"http", "https", "mailto"}, strip=True)
    if not bleach.clean(cleaned, tags=[], strip=True).replace("&nbsp;", " ").strip():
        return ""
    return cleaned

def department_view(view_func):
    @wraps(view_func)
    def wrapped(request, department_slug, *args, **kwargs):
        department = get_object_or_404(Department.objects.select_related("faculty"), slug=department_slug)
        with use_department_database(department):
            return view_func(request, department, *args, **kwargs)
    return wrapped

def can_manage(user, department):
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.role == User.Role.ADMIN:
        return True
    if user.role == User.Role.DEAN:
        return user.faculty_id == department.faculty_id
    return user.role in {User.Role.HEAD, User.Role.TEACHER} and user.department_id == department.id

def can_access_department(user, department):
    if not user.is_authenticated:
        return True
    if user.role == User.Role.STUDENT:
        return user.department_id == department.id
    return can_manage(user, department)

def department_queryset_for(user):
    departments = Department.objects.select_related("faculty")
    if not user.is_authenticated or user.is_superuser or user.role == User.Role.ADMIN:
        return departments
    if user.role == User.Role.DEAN:
        return departments.filter(faculty_id=user.faculty_id)
    if user.department_id:
        return departments.filter(pk=user.department_id)
    return departments.none()

def faculty_queryset_for(user):
    faculties = Faculty.objects.all()
    if not user.is_authenticated or user.is_superuser or user.role == User.Role.ADMIN:
        return faculties
    if user.role == User.Role.DEAN:
        return faculties.filter(pk=user.faculty_id)
    if user.department_id:
        return faculties.filter(departments__pk=user.department_id)
    return faculties.none()

def allowed_account_roles(user):
    if user.is_superuser or user.role == User.Role.ADMIN:
        return [User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER, User.Role.STUDENT]
    if user.role == User.Role.DEAN:
        return [User.Role.HEAD, User.Role.TEACHER, User.Role.STUDENT]
    if user.role == User.Role.HEAD:
        return [User.Role.TEACHER, User.Role.STUDENT]
    if user.role == User.Role.TEACHER:
        return [User.Role.STUDENT]
    return []

def account_scope_filter(user):
    if user.is_superuser or user.role == User.Role.ADMIN:
        return Q()
    if user.role == User.Role.DEAN:
        return Q(faculty_id=user.faculty_id, role__in=[User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER, User.Role.STUDENT]) | Q(role=User.Role.STUDENT, department_id__isnull=True)
    return Q(department_id=user.department_id, role__in=[User.Role.HEAD, User.Role.TEACHER, User.Role.STUDENT]) | Q(role=User.Role.STUDENT, department_id__isnull=True)

def can_assign_student(user, student):
    if not user.is_authenticated or student.role != User.Role.STUDENT:
        return False
    if user.is_superuser or user.role == User.Role.ADMIN:
        return True
    if student.department_id:
        department = Department.objects.filter(pk=student.department_id).first()
        return bool(department and can_access_department(user, department))
    return user.role in {User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER}

def home(request):
    if request.user.is_authenticated and request.user.role == User.Role.STUDENT:
        assigned_department = Department.objects.select_related("faculty").filter(pk=request.user.department_id).first()
        if assigned_department:
            return redirect("department_home", department_slug=assigned_department.slug)
        return render(request, "learning/home.html", {"faculties": [], "assigned_department": None, "student_waiting": True})

    faculties = list(faculty_queryset_for(request.user).annotate(department_count=Count("departments")).order_by("id"))
    dean_names = _staff_names(User.Role.DEAN, "faculty_id", [faculty.id for faculty in faculties])
    for faculty in faculties:
        faculty.dean_name = dean_names.get(faculty.id, "Dean not assigned")
    return render(request, "learning/home.html", {"faculties": faculties, "assigned_department": None})


def public_page(request, slug):
    page = get_object_or_404(SitePage, slug=slug)
    page.safe_content = _clean_rich_text(page.content_html)
    context = {"page": page}
    if page.slug == SitePage.Slug.CONTACT:
        form = ContactMessageForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            form.save()
            messages.success(request, "Thank you. Your message has been sent to the university team.")
            return redirect("contact_us")
        context["form"] = form
    return render(request, "learning/public_page.html", context)


def _public_error_page(request, status, title, message):
    return render(request, "errors/error_page.html", {
        "status_code": status,
        "title": title,
        "message": message,
    }, status=status)


def bad_request(request, exception=None):
    return _public_error_page(request, 400, "Bad request", "We could not process that request. Please check the address or try again.")


def permission_denied(request, exception=None):
    return _public_error_page(request, 403, "Access unavailable", "You do not have permission to view this page.")


def page_not_found(request, exception=None):
    return _public_error_page(request, 404, "Page not found", "The page may have moved, or the address may be incorrect.")


def server_error(request):
    return _public_error_page(request, 500, "Something went wrong", "We could not load this page right now. Please try again shortly.")

def faculty_departments(request, faculty_slug):
    if request.user.is_authenticated and request.user.role == User.Role.STUDENT:
        department = Department.objects.filter(pk=request.user.department_id).first()
        if department:
            return redirect("department_home", department_slug=department.slug)
        return redirect("home")
    faculty = get_object_or_404(faculty_queryset_for(request.user), slug=faculty_slug)
    faculty.safe_summary = _clean_rich_text(faculty.summary)
    departments = list(department_queryset_for(request.user).filter(faculty=faculty).order_by("name"))
    head_names = _staff_names(User.Role.HEAD, "department_id", [department.id for department in departments])
    for department in departments:
        department.head_name = head_names.get(department.id, "Head not assigned")
        try:
            with use_department_database(department):
                department.course_count = Course.objects.count()
        except DatabaseError:
            logger.exception("Could not count courses for department %s", department.slug)
            department.course_count = 0
    bachelor_departments = [department for department in departments if department.offers_bachelors]
    masters_departments = [department for department in departments if department.offers_masters]
    for department in departments:
        department.safe_summary = _clean_rich_text(department.summary)
    return render(request, "learning/faculty.html", {"faculty": faculty,
        "bachelor_departments": bachelor_departments, "masters_departments": masters_departments})


def _staff_names(role, scope_field, scope_ids):
    if not scope_ids:
        return {}
    accounts = User.objects.filter(role=role, **{f"{scope_field}__in": scope_ids}).order_by("id")
    names = {}
    for account in accounts:
        names.setdefault(getattr(account, scope_field), account.get_full_name() or account.username)
    return names


def _account_names(account_ids):
    if not account_ids:
        return {}
    return {account.id: account.get_full_name() or account.username
            for account in User.objects.filter(id__in=account_ids)}

@department_view
def department_home(request, department):
    if not can_access_department(request.user, department):
        raise PermissionDenied
    courses = list(Course.objects.filter(is_published=True).annotate(lesson_count=Count("lessons"))
                   .order_by("year", "semester", "course_code"))
    teacher_names = _account_names([course.teacher_id for course in courses if course.teacher_id])
    for course in courses:
        course.teacher_label = teacher_names.get(course.teacher_id, "Instructor not assigned")
    enrolled_ids = set()
    completed_ids = set()
    if request.user.is_authenticated:
        enrolled_ids = set(Enrollment.objects.filter(student_id=request.user.id).values_list("course_id", flat=True))
        completed_ids = set(Enrollment.objects.filter(student_id=request.user.id, completed_at__isnull=False).values_list("course_id", flat=True))
    department.safe_summary = _clean_rich_text(department.summary)
    return render(request, "learning/department.html", {"department": department, "courses": courses,
        "enrolled_ids": enrolled_ids, "completed_ids": completed_ids, "can_manage": can_manage(request.user, department)})

@department_view
def course_detail(request, department, course_id):
    if not can_access_department(request.user, department):
        raise PermissionDenied
    courses = Course.objects.annotate(lesson_count=Count("lessons")).order_by("year", "semester", "course_code")
    if not can_manage(request.user, department):
        courses = courses.filter(is_published=True)
    course = get_object_or_404(courses, pk=course_id)
    lessons = course.lessons.all()
    enrolled = request.user.is_authenticated and Enrollment.objects.filter(student_id=request.user.id, course=course).exists()
    completed = set()
    if enrolled:
        completed = set(LessonCompletion.objects.filter(student_id=request.user.id, lesson__course=course).values_list("lesson_id", flat=True))
    tests = course.class_tests.filter(is_published=True)
    progress_percent = round(len(completed) / course.lesson_count * 100) if course.lesson_count else 0
    return render(request, "learning/course.html", {"department": department, "course": course, "lessons": lessons,
        "enrolled": enrolled, "completed": completed, "tests": tests, "progress_percent": progress_percent,
        "can_manage": can_manage(request.user, department)})

@department_view
@login_required
@require_POST
def enroll(request, department, course_id):
    if not can_access_department(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id, is_published=True)
    Enrollment.objects.get_or_create(student_id=request.user.id, course=course)
    messages.success(request, "You are enrolled in this course.")
    return redirect("course_detail", department_slug=department.slug, course_id=course.id)

@department_view
@login_required
def lesson_detail(request, department, course_id, lesson_id):
    if not can_access_department(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id)
    lesson = get_object_or_404(Lesson, pk=lesson_id, course=course)
    manageable = can_manage(request.user, department)
    enrolled = Enrollment.objects.filter(student_id=request.user.id, course=course).exists()
    if not enrolled and not manageable:
        raise PermissionDenied
    questions = lesson.questions.all()
    completion = LessonCompletion.objects.filter(student_id=request.user.id, lesson=lesson).first() if enrolled else None
    if request.method == "POST":
        if not enrolled:
            raise PermissionDenied
        if not questions.exists():
            logger.error("Lesson %s has no required end assessment", lesson.id)
            messages.error(request, "This lecture has no required questions yet. Please contact the instructor.")
        else:
            answers = {str(q.id): request.POST.get(f"answer_{q.id}", "").strip() for q in questions}
            valid = all(answers[str(q.id)] for q in questions)
            correct = valid and all(_answer_matches(q, answers[str(q.id)]) for q in questions)
            with transaction.atomic(using=department.database_alias):
                LessonAttempt.objects.create(student_id=request.user.id, lesson=lesson, answers=answers, is_correct=bool(correct))
                if correct:
                    LessonCompletion.objects.get_or_create(student_id=request.user.id, lesson=lesson)
                    _update_course_completion(course, request.user.id)
                    completion = LessonCompletion.objects.filter(student_id=request.user.id, lesson=lesson).first()
            if correct:
                messages.success(request, "Correct! This lecture is complete.")
            else:
                messages.error(request, "One or more answers are incorrect. Please try again.")
        return redirect("lesson_detail", department_slug=department.slug, course_id=course.id, lesson_id=lesson.id)
    return render(request, "learning/lesson.html", {"department": department, "course": course, "lesson": lesson,
        "questions": questions, "completion": completion, "can_manage": manageable, "enrolled": enrolled})

@department_view
@login_required
def class_test(request, department, course_id, test_number):
    if not can_access_department(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id)
    if not Enrollment.objects.filter(student_id=request.user.id, course=course).exists():
        raise PermissionDenied
    test = get_object_or_404(ClassTest, course=course, test_number=test_number, is_published=True)
    if test.after_lesson:
        required_lessons = course.lessons.filter(position__lte=test.after_lesson)
        done_count = LessonCompletion.objects.filter(student_id=request.user.id, lesson__in=required_lessons).count()
        if not required_lessons.exists() or done_count < required_lessons.count():
            messages.error(request, f"Complete the lectures through lecture {test.after_lesson} before taking this class test.")
            return redirect("course_detail", department_slug=department.slug, course_id=course.id)
    submission = TestSubmission.objects.filter(student_id=request.user.id, test=test).first()
    questions = test.questions.all()
    if request.method == "POST" and not submission:
        answers, uploads, pending_uploads = {}, {}, {}
        errors = []
        for question in questions:
            key = str(question.id)
            if question.kind == TestQuestion.Kind.FILE:
                upload = request.FILES.get(f"answer_{key}")
                if not upload:
                    errors.append(f"{question.prompt}: Upload a file.")
                elif upload.size > 10 * 1024 * 1024:
                    errors.append(f"{question.prompt}: Files must be 10 MB or smaller.")
                else:
                    pending_uploads[key] = upload
            else:
                answer = request.POST.get(f"answer_{key}", "").strip()
                if question.kind == TestQuestion.Kind.LONG:
                    answer = bleach.clean(answer, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                                          protocols={"http", "https", "mailto"}, strip=True)
                    answer_text = bleach.clean(answer, tags=[], strip=True).strip()
                else:
                    answer_text = answer
                if not answer_text:
                    errors.append(f"{question.prompt}: An answer is required.")
                else:
                    answers[key] = answer
        if errors:
            messages.error(request, " ".join(errors))
        elif not questions.exists():
            messages.error(request, "The instructor has not added questions to this test yet.")
        else:
            private_storage = FileSystemStorage(location=settings.PRIVATE_UPLOAD_ROOT)
            for question_id, upload in pending_uploads.items():
                uploads[question_id] = private_storage.save(
                    f"class-tests/{department.slug}/{request.user.id}/{Path(upload.name).name}", upload)
            TestSubmission.objects.create(student_id=request.user.id, test=test, answers=answers, uploads=uploads)
            messages.success(request, "Your class test has been submitted.")
            return redirect("class_test", department_slug=department.slug, course_id=course.id, test_number=test.test_number)
    return render(request, "learning/class_test.html", {"department": department, "course": course, "test": test,
        "questions": questions, "submission": submission})

@department_view
@login_required
def staff_dashboard(request, department):
    if not can_manage(request.user, department):
        raise PermissionDenied
    courses = Course.objects.annotate(lesson_count=Count("lessons")).order_by("year", "semester", "course_code")
    teacher_ids = {course.teacher_id for course in courses if course.teacher_id}
    teachers = User.objects.in_bulk(teacher_ids)
    for course in courses:
        course.teacher_label = (teachers[course.teacher_id].get_full_name() or teachers[course.teacher_id].username) if course.teacher_id in teachers else "Unassigned"
    return render(request, "learning/staff_dashboard.html", {"department": department, "courses": courses, "teachers": teachers})

@department_view
@login_required
def test_submissions(request, department, course_id, test_number):
    if not can_manage(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id)
    test = get_object_or_404(ClassTest, course=course, test_number=test_number)
    submissions = list(test.submissions.order_by("-submitted_at"))
    students = User.objects.in_bulk({submission.student_id for submission in submissions})
    for submission in submissions:
        submission.student = students.get(submission.student_id)
    questions = list(test.questions.all())
    for submission in submissions:
        submission.response_rows = []
        for question in questions:
            file_url = ""
            if question.kind == TestQuestion.Kind.FILE and submission.uploads.get(str(question.id)):
                file_url = reverse("test_file", kwargs={"department_slug": department.slug, "course_id": course.id,
                    "test_number": test.test_number, "student_id": submission.student_id, "question_id": question.id})
            submission.response_rows.append({"question": question, "answer": submission.answers.get(str(question.id), ""), "file_url": file_url})
            if question.kind == TestQuestion.Kind.LONG:
                submission.response_rows[-1]["answer_html"] = bleach.clean(
                    submission.response_rows[-1]["answer"], tags=ALLOWED_TAGS,
                    attributes=ALLOWED_ATTRIBUTES, protocols={"http", "https", "mailto"}, strip=True,
                )
    return render(request, "learning/test_submissions.html", {"department": department, "course": course,
        "test": test, "submissions": submissions, "questions": questions})

@department_view
@login_required
def test_file(request, department, course_id, test_number, student_id, question_id):
    course = get_object_or_404(Course, pk=course_id)
    test = get_object_or_404(ClassTest, course=course, test_number=test_number)
    if request.user.id != student_id and not can_manage(request.user, department):
        raise PermissionDenied
    submission = get_object_or_404(TestSubmission, test=test, student_id=student_id)
    question = get_object_or_404(TestQuestion, test=test, pk=question_id, kind=TestQuestion.Kind.FILE)
    name = submission.uploads.get(str(question.id))
    private_storage = FileSystemStorage(location=settings.PRIVATE_UPLOAD_ROOT)
    if not name or not private_storage.exists(name):
        raise Http404
    return FileResponse(private_storage.open(name, "rb"), as_attachment=True, filename=Path(name).name)

@department_view
@login_required
def course_create(request, department):
    if not can_manage(request.user, department):
        raise PermissionDenied
    form = CourseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        course = form.save(commit=False)
        teacher_id = request.user.id if request.user.role == User.Role.TEACHER else request.POST.get("teacher_id") or request.user.id
        try:
            teacher = User.objects.get(pk=teacher_id, role__in=[User.Role.TEACHER, User.Role.HEAD, User.Role.DEAN, User.Role.ADMIN])
        except (User.DoesNotExist, ValueError):
            form.add_error(None, "The selected instructor could not be found.")
        else:
            if not can_manage(teacher, department):
                form.add_error(None, "The selected instructor is not assigned to this department.")
            else:
                course.teacher_id = teacher.id
                course.save()
                messages.success(request, "Course created.")
                return redirect("staff_dashboard", department_slug=department.slug)
    teachers = User.objects.filter(role__in=[User.Role.TEACHER, User.Role.HEAD, User.Role.DEAN, User.Role.ADMIN])
    if request.user.role == User.Role.DEAN:
        teachers = teachers.filter(faculty_id=department.faculty_id)
    elif request.user.role != User.Role.ADMIN and not request.user.is_superuser:
        teachers = teachers.filter(department_id=department.id)
    teachers = teachers.order_by("username")
    return render(request, "learning/course_form.html", {"department": department, "form": form, "teachers": teachers})

@department_view
@login_required
def lesson_create(request, department, course_id):
    if not can_manage(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id)
    form = LessonForm(request.POST or None)
    question_formset = LessonQuestionFormSet(request.POST or None, prefix="questions")
    if request.method == "POST" and form.is_valid() and question_formset.is_valid():
        data = form.cleaned_data
        expected_position = course.lessons.count() + 1
        if data["position"] != expected_position:
            form.add_error("position", f"The next lecture number must be {expected_position}.")
        else:
            content = bleach.clean(data["content_html"], tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                                   protocols={"http", "https", "mailto"}, strip=True)
            if not content.strip():
                form.add_error("content_html", "Lecture content is required.")
            else:
                questions = [question_form.cleaned_data for question_form in question_formset
                             if question_form.cleaned_data and not question_form.cleaned_data.get("DELETE")]
                with transaction.atomic(using=department.database_alias):
                    lesson = Lesson.objects.create(course=course, title=data["title"], position=data["position"], content_html=content)
                    for position, question in enumerate(questions, start=1):
                        LessonQuestion.objects.create(lesson=lesson, prompt=question["prompt"], kind=question["kind"],
                            choices=question.get("choice_list", []), correct_answer=question["correct_answer"].strip(), position=position)
                    Enrollment.objects.filter(course=course).update(completed_at=None)
                messages.success(request, "Lecture and required end questions created.")
                return redirect("course_detail", department_slug=department.slug, course_id=course.id)
    return render(request, "learning/lesson_form.html", {"department": department, "course": course,
        "form": form, "question_formset": question_formset})

@department_view
@login_required
def test_create(request, department, course_id):
    if not can_manage(request.user, department):
        raise PermissionDenied
    course = get_object_or_404(Course, pk=course_id)
    lesson_count = course.lessons.count()
    form = ClassTestForm(request.POST or None, lesson_count=lesson_count)
    question_formset = TestQuestionFormSet(request.POST or None, prefix="questions")
    if request.method == "POST" and form.is_valid() and question_formset.is_valid():
        data = form.cleaned_data
        after_lesson = int(data["after_lesson"])
        current_max = ClassTest.objects.filter(course=course).order_by("-test_number").values_list("test_number", flat=True).first() or 0
        next_number = current_max + 1
        questions = [question_form.cleaned_data for question_form in question_formset
                     if question_form.cleaned_data and not question_form.cleaned_data.get("DELETE")]
        with transaction.atomic(using=department.database_alias):
            test = ClassTest.objects.create(course=course, test_number=next_number,
                title=data["title"], after_lesson=after_lesson, is_published=True)
            for position, question in enumerate(questions, start=1):
                TestQuestion.objects.create(test=test, prompt=question["prompt"], kind=question["kind"],
                    choices=question.get("choice_list", []),
                    correct_answer=question.get("correct_answer", "").strip(), position=position)
        messages.success(request, f"Class test {next_number} created.")
        return redirect("course_detail", department_slug=department.slug, course_id=course.id)
    return render(request, "learning/test_form.html", {"department": department, "course": course,
        "form": form, "question_formset": question_formset})

def _answer_matches(question, answer):
    expected = question.correct_answer.strip().casefold()
    actual = answer.strip().casefold()
    return actual == expected

def _update_course_completion(course, student_id):
    lesson_ids = list(course.lessons.values_list("id", flat=True))
    if lesson_ids and LessonCompletion.objects.filter(student_id=student_id, lesson_id__in=lesson_ids).count() == len(lesson_ids):
        Enrollment.objects.filter(student_id=student_id, course=course).update(completed_at=timezone.now())

def signup(request):
    form = StudentSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.role = User.Role.STUDENT
        user.save()
        login(request, user)
        messages.success(request, "Your student account is ready. A staff member will assign your department before you enroll in a course.")
        return redirect("home")
    return render(request, "registration/signup.html", {"form": form})


def _staff_scope(user):
    return user.is_superuser or user.role in {User.Role.ADMIN, User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER}


@login_required
def management_home(request):
    if not _staff_scope(request.user):
        raise PermissionDenied
    if request.user.is_superuser or request.user.role == User.Role.ADMIN:
        return redirect("admin_panel")
    if request.user.role == User.Role.DEAN:
        return redirect("dean_panel")
    if request.user.role == User.Role.HEAD:
        return redirect("depthead_panel")
    if request.user.department_id:
        return redirect("staff_dashboard", department_slug=get_object_or_404(Department, pk=request.user.department_id).slug)
    raise PermissionDenied


@login_required
def role_panel(request, panel_role):
    user = request.user
    role_map = {"admin": User.Role.ADMIN, "dean": User.Role.DEAN, "depthead": User.Role.HEAD}
    required_role = role_map[panel_role]
    if not (user.is_superuser or user.role == required_role):
        raise PermissionDenied
    departments = department_queryset_for(user)
    scoped_accounts = User.objects.filter(account_scope_filter(user)).order_by("role", "username")
    return render(request, "learning/management_panel.html", {
        "panel_role": panel_role, "departments": departments,
        "backend_departments": departments,
        "faculty_count": Faculty.objects.count() if panel_role == "admin" else None,
        "department_count": departments.count(),
        "student_count": scoped_accounts.filter(role=User.Role.STUDENT).count(),
        "unassigned_count": scoped_accounts.filter(role=User.Role.STUDENT, department_id__isnull=True).count(),
    })


def _is_admin(user):
    return user.is_superuser or user.role == User.Role.ADMIN


@login_required
def site_page_management(request):
    if not _is_admin(request.user):
        raise PermissionDenied
    pages = list(SitePage.objects.all())
    return render(request, "learning/site_page_management.html", {
        "pages": pages,
        "unread_count": ContactMessage.objects.filter(is_read=False).count(),
        "departments": department_queryset_for(request.user),
    })


@login_required
def site_page_edit(request, slug):
    if not _is_admin(request.user):
        raise PermissionDenied
    page = get_object_or_404(SitePage, slug=slug)
    form = SitePageForm(request.POST or None, instance=page)
    if request.method == "POST" and form.is_valid():
        edited_page = form.save(commit=False)
        edited_page.content_html = _clean_rich_text(form.cleaned_data["content_html"])
        edited_page.save()
        messages.success(request, f"{edited_page.get_slug_display()} page updated.")
        return redirect("site_page_management")
    return render(request, "learning/site_page_edit.html", {
        "page": page, "form": form, "departments": department_queryset_for(request.user),
    })


@login_required
def contact_message_inbox(request):
    if not _is_admin(request.user):
        raise PermissionDenied
    return render(request, "learning/contact_message_inbox.html", {
        "contact_messages": ContactMessage.objects.all()[:100],
        "unread_count": ContactMessage.objects.filter(is_read=False).count(),
        "departments": department_queryset_for(request.user),
    })


@login_required
@require_POST
def contact_message_mark_read(request, message_id):
    if not _is_admin(request.user):
        raise PermissionDenied
    contact_message = get_object_or_404(ContactMessage, pk=message_id)
    contact_message.is_read = not contact_message.is_read
    contact_message.save(update_fields=["is_read"])
    return redirect("contact_message_inbox")


def _remove_department_storage(department):
    database_path = settings.BASE_DIR / "department_databases" / f"{department.slug}.sqlite3"
    if department.database_alias in connections.databases:
        connections[department.database_alias].close()
    database_path.unlink(missing_ok=True)
    upload_directory = Path(settings.PRIVATE_UPLOAD_ROOT) / "class-tests" / department.slug
    if upload_directory.exists():
        shutil.rmtree(upload_directory)


@login_required
def faculty_edit(request, faculty_id):
    if not _is_admin(request.user):
        raise PermissionDenied
    faculty = get_object_or_404(Faculty, pk=faculty_id)
    form = FacultyForm(request.POST or None, instance=faculty)
    if request.method == "POST" and form.is_valid():
        edited_faculty = form.save(commit=False)
        edited_faculty.summary = _clean_rich_text(form.cleaned_data["summary"])
        edited_faculty.save()
        messages.success(request, "Faculty updated.")
        return redirect("faculty_management")
    return render(request, "learning/catalog_edit.html", {
        "catalog_name": faculty.name, "catalog_slug": faculty.slug, "catalog_type": "faculty", "form": form,
        "cancel_url": reverse("faculty_management"), "departments": department_queryset_for(request.user),
    })


@login_required
@require_POST
def faculty_delete(request, faculty_id):
    if not _is_admin(request.user):
        raise PermissionDenied
    faculty = get_object_or_404(Faculty, pk=faculty_id)
    departments = list(faculty.departments.all())
    department_ids = [department.id for department in departments]
    User.objects.filter(department_id__in=department_ids).update(department_id=None, faculty_id=None)
    User.objects.filter(faculty_id=faculty.id).update(faculty_id=None)
    for department in departments:
        _remove_department_storage(department)
    faculty.delete()
    messages.success(request, f"{faculty.name} and its departments were deleted.")
    return redirect("faculty_management")


@login_required
def department_edit(request, department_id):
    if not _is_admin(request.user):
        raise PermissionDenied
    department = get_object_or_404(Department.objects.select_related("faculty"), pk=department_id)
    form = DepartmentEditForm(request.POST or None, instance=department)
    if request.method == "POST" and form.is_valid():
        edited_department = form.save(commit=False)
        edited_department.summary = _clean_rich_text(form.cleaned_data["summary"])
        edited_department.save()
        User.objects.filter(department_id=department.id).update(faculty_id=edited_department.faculty_id)
        messages.success(request, "Department updated.")
        return redirect("department_management")
    return render(request, "learning/catalog_edit.html", {
        "catalog_name": department.name, "catalog_slug": department.slug, "catalog_type": "department", "form": form,
        "cancel_url": reverse("department_management"), "departments": department_queryset_for(request.user),
    })


@login_required
@require_POST
def department_delete(request, department_id):
    if not _is_admin(request.user):
        raise PermissionDenied
    department = get_object_or_404(Department, pk=department_id)
    User.objects.filter(department_id=department.id).update(department_id=None)
    _remove_department_storage(department)
    department.delete()
    messages.success(request, "Department and its isolated database were deleted.")
    return redirect("department_management")


@login_required
def faculty_management(request):
    if not _is_admin(request.user):
        raise PermissionDenied
    form = FacultyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        faculty = form.save(commit=False)
        faculty.summary = _clean_rich_text(form.cleaned_data["summary"])
        faculty.save()
        messages.success(request, "Faculty created.")
        return redirect("faculty_management")
    faculties = Faculty.objects.annotate(department_count=Count("departments"))
    return render(request, "learning/faculty_management.html", {"form": form, "faculties": faculties,
        "departments": department_queryset_for(request.user)})


@login_required
def department_management(request):
    if not _is_admin(request.user):
        raise PermissionDenied
    form = DepartmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        department = form.save(commit=False)
        department.summary = _clean_rich_text(form.cleaned_data["summary"])
        department.database_alias = f"dept_{department.slug.replace('-', '_')}"
        if Department.objects.filter(database_alias=department.database_alias).exists():
            form.add_error("slug", "This slug conflicts with an existing department database name.")
        else:
            department.save()
            database_path = settings.BASE_DIR / "department_databases" / f"{department.slug}.sqlite3"
            try:
                alias = configure_department_database(department)
                call_command("migrate", database=alias, interactive=False, verbosity=0)
            except Exception:
                logger.exception("Could not create the database for department %s", department.slug)
                department.delete()
                database_path.unlink(missing_ok=True)
                form.add_error(None, "The department database could not be initialized. Check the application log.")
            else:
                messages.success(request, "Department and its database created.")
                return redirect("department_management")
    departments = Department.objects.select_related("faculty")
    return render(request, "learning/department_management.html", {"form": form, "departments": departments,
        "backend_departments": departments})


@login_required
def course_management(request):
    if not _is_admin(request.user):
        raise PermissionDenied
    departments = list(Department.objects.select_related("faculty"))
    for department in departments:
        try:
            with use_department_database(department):
                department.course_count = Course.objects.count()
        except DatabaseError:
            logger.exception("Could not count courses for department %s", department.slug)
            department.course_count = 0
    return render(request, "learning/course_management.html", {"departments": departments,
        "backend_departments": departments})


def _teacher_course_choices(departments):
    choices = []
    for department in departments:
        try:
            with use_department_database(department):
                courses = Course.objects.order_by("course_code").values_list("id", "course_code", "title")
                choices.extend((f"{department.id}:{course_id}",
                                f"{department.name} · {code} · {title}")
                               for course_id, code, title in courses)
        except DatabaseError:
            logger.exception("Could not load teacher course choices for %s", department.slug)
    return choices


def _resolve_teacher_courses(selected_values, departments):
    """Resolve a teacher's courses within one authorized department database."""
    if not selected_values:
        return None, [], "Choose at least one course for this teacher."

    parsed = []
    for value in selected_values:
        department_value, separator, course_value = value.partition(":")
        if not separator or not department_value.isdecimal() or not course_value.isdecimal():
            return None, [], "Choose valid courses from the list."
        parsed.append((int(department_value), int(course_value)))

    department_ids = {department_id for department_id, _ in parsed}
    if len(department_ids) != 1:
        return None, [], "Choose courses from one department at a time."

    department = departments.filter(pk=department_ids.pop()).first()
    if department is None:
        return None, [], "Choose courses from a department you are allowed to manage."

    course_ids = list(dict.fromkeys(course_id for _, course_id in parsed))
    try:
        with use_department_database(department):
            existing_ids = set(Course.objects.filter(pk__in=course_ids).values_list("id", flat=True))
    except DatabaseError:
        logger.exception("Could not verify selected courses for department %s", department.slug)
        return None, [], "The department course database is unavailable. Check the application log."
    if existing_ids != set(course_ids):
        return None, [], "One or more selected courses no longer exist. Choose the courses again."

    return department, course_ids, None


def _clear_teacher_courses(account_id, departments):
    for department in departments:
        with use_department_database(department):
            Course.objects.filter(teacher_id=account_id).update(teacher_id=None)


def _assign_teacher_courses(account_id, department, course_ids):
    with use_department_database(department):
        assigned_count = Course.objects.filter(pk__in=course_ids).update(teacher_id=account_id)
    if assigned_count != len(course_ids):
        raise DatabaseError("The selected course set changed during assignment.")


def _restore_teacher_courses(account_id, selected_values, departments):
    ids_by_department = {}
    for value in selected_values:
        department_id, _, course_id = value.partition(":")
        ids_by_department.setdefault(int(department_id), []).append(int(course_id))
    for department in departments:
        course_ids = ids_by_department.get(department.id, [])
        if course_ids:
            with use_department_database(department):
                restored_count = Course.objects.filter(pk__in=course_ids).update(teacher_id=account_id)
            if restored_count != len(course_ids):
                raise DatabaseError("A previous teacher course assignment could not be restored.")


def _account_can_manage(manager, account):
    if manager.is_superuser or manager.role == User.Role.ADMIN:
        return True
    if account.is_superuser or account.role == User.Role.ADMIN:
        return False
    if manager.role == User.Role.DEAN:
        return account.faculty_id == manager.faculty_id or (
            account.role == User.Role.STUDENT and account.department_id is None
        )
    if manager.role == User.Role.HEAD:
        return account.department_id == manager.department_id or (
            account.role == User.Role.STUDENT and account.department_id is None
        )
    if manager.role == User.Role.TEACHER:
        return account.role == User.Role.STUDENT and account.department_id in {None, manager.department_id}
    return False


def _decorate_account(account, manager, departments, faculties):
    account.assigned_department = departments.get(account.department_id)
    account.assigned_faculty = faculties.get(account.faculty_id)
    account.can_edit_account = _account_can_manage(manager, account)
    account.can_delete_account = account.can_edit_account
    account.assignment_form = StudentDepartmentForm(
        departments=department_queryset_for(manager),
        initial={"department": account.department_id} if account.department_id else None,
    ) if account.role == User.Role.STUDENT and can_assign_student(manager, account) else None
    return account


@login_required
def account_management(request):
    if not _staff_scope(request.user):
        raise PermissionDenied
    role_groups = []
    role_headings = {
        User.Role.ADMIN: "Administrators", User.Role.DEAN: "Faculty Deans",
        User.Role.HEAD: "Department Heads", User.Role.TEACHER: "Teachers",
    }
    scope = account_scope_filter(request.user)
    for role in (User.Role.ADMIN, User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER):
        role_query = User.objects.filter(scope, role=role).order_by("username")
        role_count = role_query.count()
        role_accounts = list(role_query[:2])
        department_ids = {account.department_id for account in role_accounts if account.department_id}
        faculty_ids = {account.faculty_id for account in role_accounts if account.faculty_id}
        departments = {department.id: department for department in Department.objects.filter(id__in=department_ids)}
        faculties = {faculty.id: faculty for faculty in Faculty.objects.filter(id__in=faculty_ids)}
        for account in role_accounts:
            _decorate_account(account, request.user, departments, faculties)
        role_slug = {
            User.Role.ADMIN: "administrators", User.Role.DEAN: "deans",
            User.Role.HEAD: "department-heads", User.Role.TEACHER: "teachers",
        }[role]
        role_groups.append({
            "role": role, "label": User.Role(role).label,
            "heading": role_headings[role], "accounts": role_accounts,
            "count": role_count,
            "role_slug": role_slug,
        })

    visible_departments = list(department_queryset_for(request.user).order_by("name"))
    visible_department_ids = {department.id for department in visible_departments}
    student_counts = {
        item["department_id"]: item["total"]
        for item in User.objects.filter(role=User.Role.STUDENT, department_id__in=visible_department_ids)
        .values("department_id").annotate(total=Count("id"))
    }
    for department in visible_departments:
        department.student_count = student_counts.get(department.id, 0)
    unassigned_count = User.objects.filter(scope, role=User.Role.STUDENT, department_id__isnull=True).count()
    return render(request, "learning/account_management.html", {
        "role_groups": role_groups, "department_cards": visible_departments,
        "unassigned_count": unassigned_count, "departments": department_queryset_for(request.user),
    })


def _account_role_data(manager, role):
    accounts = list(User.objects.filter(account_scope_filter(manager), role=role).order_by("first_name", "username"))
    department_ids = {account.department_id for account in accounts if account.department_id}
    faculty_ids = {account.faculty_id for account in accounts if account.faculty_id}
    departments = {item.id: item for item in Department.objects.filter(id__in=department_ids)}
    faculties = {item.id: item for item in Faculty.objects.filter(id__in=faculty_ids)}
    for account in accounts:
        _decorate_account(account, manager, departments, faculties)
    return accounts


@login_required
def account_role_list(request, role_slug):
    if not _staff_scope(request.user):
        raise PermissionDenied
    role_by_slug = {
        "administrators": User.Role.ADMIN, "deans": User.Role.DEAN,
        "department-heads": User.Role.HEAD, "teachers": User.Role.TEACHER,
    }
    role = role_by_slug.get(role_slug)
    if role is None:
        raise Http404
    accounts = _account_role_data(request.user, role)
    return render(request, "learning/account_role_list.html", {
        "accounts": accounts, "heading": {
            User.Role.ADMIN: "Administrators", User.Role.DEAN: "Faculty Deans",
            User.Role.HEAD: "Department Heads", User.Role.TEACHER: "Teachers",
        }[role], "departments": department_queryset_for(request.user),
    })


def _student_roster_context(manager, students, title):
    students = list(students.order_by("first_name", "username"))
    department_ids = {student.department_id for student in students if student.department_id}
    faculty_ids = {student.faculty_id for student in students if student.faculty_id}
    departments = {item.id: item for item in Department.objects.filter(id__in=department_ids)}
    faculties = {item.id: item for item in Faculty.objects.filter(id__in=faculty_ids)}
    for student in students:
        _decorate_account(student, manager, departments, faculties)
    return {"students": students, "heading": title, "departments": department_queryset_for(manager)}


@login_required
def department_students(request, department_id):
    if not _staff_scope(request.user):
        raise PermissionDenied
    department = get_object_or_404(department_queryset_for(request.user), pk=department_id)
    context = _student_roster_context(
        request.user,
        User.objects.filter(role=User.Role.STUDENT, department_id=department.id),
        f"Students · {department.name}",
    )
    context["department"] = department
    return render(request, "learning/student_roster.html", context)


@login_required
def unassigned_student_list(request):
    if not _staff_scope(request.user):
        raise PermissionDenied
    context = _student_roster_context(
        request.user,
        User.objects.filter(account_scope_filter(request.user), role=User.Role.STUDENT, department_id__isnull=True),
        "Students without a department",
    )
    return render(request, "learning/student_roster.html", context)


@login_required
def account_edit(request, account_id):
    if not _staff_scope(request.user):
        raise PermissionDenied
    account = get_object_or_404(User.objects.filter(account_scope_filter(request.user)), pk=account_id)
    if not _account_can_manage(request.user, account):
        raise PermissionDenied
    departments = department_queryset_for(request.user)
    faculties = faculty_queryset_for(request.user)
    editable_roles = list(dict.fromkeys([account.role, *allowed_account_roles(request.user)]))
    if request.user.is_superuser or request.user.role == User.Role.ADMIN:
        editable_roles = [User.Role.ADMIN, User.Role.DEAN, User.Role.HEAD, User.Role.TEACHER, User.Role.STUDENT]
    teacher_courses = _teacher_course_choices(departments) if User.Role.TEACHER in editable_roles else []
    current_teacher_courses = []
    if account.role == User.Role.TEACHER:
        for department in departments:
            try:
                with use_department_database(department):
                    course_ids = Course.objects.filter(teacher_id=account.id).order_by("course_code").values_list("id", flat=True)
                    current_teacher_courses.extend(f"{department.id}:{course_id}" for course_id in course_ids)
            except DatabaseError:
                logger.exception("Could not load current courses for teacher account %s", account.id)
    form = AccountEditForm(
        request.POST or None, instance=account, allowed_roles=editable_roles,
        departments=departments, faculties=faculties, teacher_courses=teacher_courses,
        teacher_course_initial=current_teacher_courses,
    )
    if request.method == "POST" and form.is_valid():
        previous_role = account.role
        assigned_role = form.cleaned_data["role"]
        assigned_department = form.cleaned_data.get("department")
        assigned_faculty = form.cleaned_data.get("faculty")
        teacher_department = None
        teacher_course_ids = []
        if assigned_role == User.Role.TEACHER:
            teacher_department, teacher_course_ids, assignment_error = _resolve_teacher_courses(
                form.cleaned_data["teacher_course"], departments,
            )
            if assignment_error:
                form.add_error("teacher_course", assignment_error)
                return render(request, "learning/account_edit.html", {
                    "account": account, "form": form, "departments": departments,
                })

        previous_account_values = {
            field: getattr(account, field)
            for field in ("username", "first_name", "last_name", "email", "role", "department_id", "faculty_id")
        }
        account.username = form.cleaned_data["username"]
        account.first_name = form.cleaned_data["first_name"]
        account.last_name = form.cleaned_data["last_name"]
        account.email = form.cleaned_data["email"]
        account.role = assigned_role
        if assigned_role == User.Role.ADMIN:
            account.department_id = None
            account.faculty_id = None
        elif assigned_role == User.Role.DEAN:
            account.department_id = None
            account.faculty_id = assigned_faculty.id
        elif assigned_role == User.Role.TEACHER:
            account.department_id = teacher_department.id
            account.faculty_id = teacher_department.faculty_id
        elif assigned_department:
            account.department_id = assigned_department.id
            account.faculty_id = assigned_department.faculty_id
        else:
            account.department_id = None
            account.faculty_id = None
        account.save()

        if previous_role == User.Role.TEACHER or assigned_role == User.Role.TEACHER:
            try:
                _clear_teacher_courses(account.id, departments)
                if assigned_role == User.Role.TEACHER:
                    _assign_teacher_courses(account.id, teacher_department, teacher_course_ids)
            except DatabaseError:
                logger.exception("Could not update course assignments for teacher account %s", account.id)
                try:
                    _clear_teacher_courses(account.id, departments)
                except DatabaseError:
                    logger.exception("Could not clear partial course assignments for teacher account %s", account.id)
                for field, value in previous_account_values.items():
                    setattr(account, field, value)
                account.save()
                if previous_role == User.Role.TEACHER:
                    try:
                        _restore_teacher_courses(account.id, current_teacher_courses, departments)
                    except DatabaseError:
                        logger.exception("Could not restore previous courses for teacher account %s", account.id)
                form.add_error("teacher_course", "The selected courses could not be assigned. Check the application log.")
                return render(request, "learning/account_edit.html", {
                    "account": account, "form": form, "departments": departments,
                })
        messages.success(request, f"{account.username}'s account was updated.")
        return redirect("account_management")
    return render(request, "learning/account_edit.html", {
        "account": account, "form": form, "departments": departments,
    })


def _delete_account_learning_data(account):
    if account.role == User.Role.ADMIN or account.is_superuser:
        departments = Department.objects.all()
    elif account.department_id:
        departments = Department.objects.filter(pk=account.department_id)
    elif account.faculty_id:
        departments = Department.objects.filter(faculty_id=account.faculty_id)
    else:
        departments = Department.objects.all()
    uploaded_files = []
    for department in departments:
        try:
            with use_department_database(department):
                with transaction.atomic(using=department.database_alias):
                    submissions = TestSubmission.objects.filter(student_id=account.id)
                    for submission in submissions.only("uploads"):
                        uploaded_files.extend(submission.uploads.values())
                    submissions.delete()
                    Enrollment.objects.filter(student_id=account.id).delete()
                    LessonAttempt.objects.filter(student_id=account.id).delete()
                    LessonCompletion.objects.filter(student_id=account.id).delete()
                    Course.objects.filter(teacher_id=account.id).update(teacher_id=None)
        except DatabaseError:
            logger.exception("Could not remove learning records for account %s in %s", account.id, department.slug)
            return False
    storage = FileSystemStorage(location=settings.PRIVATE_UPLOAD_ROOT)
    for uploaded_file in uploaded_files:
        storage.delete(uploaded_file)
    return True


@login_required
@require_POST
def account_delete(request, account_id):
    if not _staff_scope(request.user):
        raise PermissionDenied
    account = get_object_or_404(User.objects.filter(account_scope_filter(request.user)), pk=account_id)
    if not _account_can_manage(request.user, account):
        raise PermissionDenied
    if not _delete_account_learning_data(account):
        messages.error(request, "This account could not be deleted because its learning records were unavailable.")
        return redirect("account_management")
    account.delete()
    messages.success(request, "Account and its linked learning records were deleted.")
    return redirect("account_management")


@login_required
def account_create(request):
    user = request.user
    roles = allowed_account_roles(user) if _staff_scope(user) else []
    if not roles:
        raise PermissionDenied
    departments = department_queryset_for(user)
    faculties = faculty_queryset_for(user)
    teacher_courses = _teacher_course_choices(departments) if User.Role.TEACHER in roles else []
    locked_department = None
    if user.role in {User.Role.HEAD, User.Role.TEACHER} and user.department_id:
        locked_department = get_object_or_404(departments, pk=user.department_id)
    form = StaffAccountForm(request.POST or None, allowed_roles=roles, departments=departments,
                            faculties=faculties, locked_department=locked_department,
                            teacher_courses=teacher_courses)
    if request.method == "POST" and form.is_valid():
        account = form.save(commit=False)
        account.role = form.cleaned_data["role"]
        assigned_department = form.cleaned_data.get("department")
        assigned_faculty = form.cleaned_data.get("faculty")
        teacher_course_ids = []
        if account.role == User.Role.DEAN:
            account.department_id = None
            account.faculty_id = assigned_faculty.id
        elif account.role == User.Role.TEACHER:
            assigned_department, teacher_course_ids, assignment_error = _resolve_teacher_courses(
                form.cleaned_data["teacher_course"], departments,
            )
            if assignment_error:
                form.add_error("teacher_course", assignment_error)
                return render(request, "learning/account_form.html", {
                    "form": form, "departments": departments,
                })
            account.department_id = assigned_department.id
            account.faculty_id = assigned_department.faculty_id
        elif assigned_department:
            account.department_id = assigned_department.id
            account.faculty_id = assigned_department.faculty_id
        else:
            account.department_id = None
            account.faculty_id = assigned_faculty.id if assigned_faculty else None
        account.save()
        if account.role == User.Role.TEACHER:
            try:
                _assign_teacher_courses(account.id, assigned_department, teacher_course_ids)
            except DatabaseError:
                logger.exception("Could not assign courses to new teacher account %s", account.id)
                try:
                    with use_department_database(assigned_department):
                        Course.objects.filter(teacher_id=account.id).update(teacher_id=None)
                except DatabaseError:
                    logger.exception("Could not clean up partial courses for teacher account %s", account.id)
                account.delete()
                form.add_error("teacher_course", "The selected course could not be assigned. Please choose it again.")
                return render(request, "learning/account_form.html", {
                    "form": form, "departments": departments,
                })
        messages.success(request, f"{account.get_role_display()} account created for {account.username}.")
        return redirect("account_management")
    return render(request, "learning/account_form.html", {"form": form, "departments": departments})


@login_required
@require_POST
def assign_student(request, account_id):
    if not _staff_scope(request.user):
        raise PermissionDenied
    student = get_object_or_404(User.objects.filter(account_scope_filter(request.user)), pk=account_id, role=User.Role.STUDENT)
    if not can_assign_student(request.user, student):
        raise PermissionDenied
    form = StudentDepartmentForm(request.POST, departments=department_queryset_for(request.user))
    if form.is_valid():
        department = form.cleaned_data["department"]
        student.department_id = department.id
        student.faculty_id = department.faculty_id
        student.save(update_fields=["department_id", "faculty_id"])
        messages.success(request, f"{student.username} is now assigned to {department.name}.")
    else:
        messages.error(request, "Select a department you are allowed to manage.")
    return redirect("account_management")
