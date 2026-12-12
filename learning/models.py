from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        DEAN = "dean", "Faculty Dean"
        HEAD = "head", "Department Head"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.STUDENT)
    faculty_id = models.PositiveBigIntegerField(null=True, blank=True)
    department_id = models.PositiveBigIntegerField(null=True, blank=True)

    def __str__(self):
        return self.get_full_name() or self.username

class Faculty(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(unique=True)
    summary = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

class Department(models.Model):
    faculty = models.ForeignKey(Faculty, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=160)
    slug = models.SlugField(unique=True)
    database_alias = models.CharField(max_length=80, unique=True)
    offers_bachelors = models.BooleanField(default=True)
    offers_masters = models.BooleanField(default=True)
    summary = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SitePage(models.Model):
    class Slug(models.TextChoices):
        ABOUT = "about", "About Us"
        CONTACT = "contact", "Contact Us"

    slug = models.SlugField(max_length=24, choices=Slug.choices, unique=True)
    title = models.CharField(max_length=180)
    content_html = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.get_slug_display()


class ContactMessage(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    message = models.TextField()
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.first_name} {self.last_name} · {self.submitted_at:%Y-%m-%d %H:%M}"

class Course(models.Model):
    class Year(models.IntegerChoices):
        FIRST = 1, "First year"
        SECOND = 2, "Second year"
        THIRD = 3, "Third year"
        FOURTH = 4, "Fourth year"
    class Semester(models.IntegerChoices):
        FIRST = 1, "1st semester"
        SECOND = 2, "2nd semester"
    course_code = models.CharField(max_length=24)
    title = models.CharField(max_length=200)
    credits = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])
    year = models.PositiveSmallIntegerField(choices=Year.choices)
    semester = models.PositiveSmallIntegerField(choices=Semester.choices, default=Semester.FIRST)
    teacher_id = models.PositiveBigIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["year", "course_code"]
        constraints = [models.UniqueConstraint(fields=["course_code"], name="unique_department_course_code")]

    def __str__(self):
        return f"{self.course_code} · {self.title}"

class Enrollment(models.Model):
    student_id = models.PositiveBigIntegerField(db_index=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    enrolled_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student_id", "course"], name="unique_student_enrollment")]

class Lesson(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=200)
    position = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    content_html = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["course", "position"], name="unique_lesson_position")]

    def __str__(self):
        return f"{self.course.course_code} · Lesson {self.position}: {self.title}"

class LessonQuestion(models.Model):
    class Kind(models.TextChoices):
        MCQ = "mcq", "Multiple choice"
        SHORT = "short", "Short answer"
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="questions")
    prompt = models.CharField(max_length=500)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    choices = models.JSONField(default=list, blank=True, help_text="MCQ options; leave empty for short answers.")
    correct_answer = models.CharField(max_length=500)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

class LessonAttempt(models.Model):
    student_id = models.PositiveBigIntegerField(db_index=True)
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attempts")
    answers = models.JSONField(default=dict)
    is_correct = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

class LessonCompletion(models.Model):
    student_id = models.PositiveBigIntegerField(db_index=True)
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="completions")
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student_id", "lesson"], name="unique_lesson_completion")]

class ClassTest(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="class_tests")
    test_number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    title = models.CharField(max_length=200)
    after_lesson = models.PositiveIntegerField(default=10)
    opens_at = models.DateTimeField(null=True, blank=True)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["test_number"]
        constraints = [models.UniqueConstraint(fields=["course", "test_number"], name="unique_course_test_number")]

class TestQuestion(models.Model):
    class Kind(models.TextChoices):
        MCQ = "mcq", "Multiple choice"
        SHORT = "short", "Short answer"
        LONG = "long", "Long answer"
        FILE = "file", "File upload"
    test = models.ForeignKey(ClassTest, on_delete=models.CASCADE, related_name="questions")
    prompt = models.CharField(max_length=600)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    choices = models.JSONField(default=list, blank=True)
    correct_answer = models.CharField(max_length=500, blank=True)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

class TestSubmission(models.Model):
    student_id = models.PositiveBigIntegerField(db_index=True)
    test = models.ForeignKey(ClassTest, on_delete=models.CASCADE, related_name="submissions")
    answers = models.JSONField(default=dict)
    uploads = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student_id", "test"], name="unique_student_test_submission")]
