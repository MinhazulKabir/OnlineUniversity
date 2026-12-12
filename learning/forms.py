from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.forms import formset_factory

from .models import ContactMessage, Course, Department, Faculty, SitePage, User


class ContactMessageForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ("first_name", "last_name", "email", "message")
        labels = {
            "first_name": "First name",
            "last_name": "Last name",
            "email": "Email address",
            "message": "Your message",
        }
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "First", "autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Last", "autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"placeholder": "you@example.com", "autocomplete": "email"}),
            "message": forms.Textarea(attrs={"rows": 6, "placeholder": "Type your message here"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "contact-input"


class SitePageForm(forms.ModelForm):
    class Meta:
        model = SitePage
        fields = ("title", "content_html")
        labels = {"title": "Page title", "content_html": "Page content"}
        widgets = {
            "content_html": forms.Textarea(attrs={"rows": 14, "class": "rich-text-fallback"}),
        }


class StudentSignupForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(label="Email address")

    class Meta:
        model = User
        fields = ("username", "first_name", "email")
        labels = {"username": "Username"}


class StaffAccountForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(required=False, label="Email address")
    role = forms.ChoiceField(label="Account role")
    department = forms.ModelChoiceField(queryset=Department.objects.none(), required=False, label="Department")
    faculty = forms.ModelChoiceField(queryset=Faculty.objects.none(), required=False, label="Faculty")
    teacher_course = forms.MultipleChoiceField(
        required=False,
        choices=(),
        label="Courses to teach",
        help_text="Choose one or more courses from a single department.",
        widget=forms.SelectMultiple(attrs={"size": 8}),
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "email")
        labels = {"username": "Username"}

    def __init__(self, *args, allowed_roles=(), departments=None, faculties=None, locked_department=None,
                 teacher_courses=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [(role, User.Role(role).label) for role in allowed_roles]
        self.fields["department"].queryset = departments if departments is not None else Department.objects.none()
        self.fields["faculty"].queryset = faculties if faculties is not None else Faculty.objects.none()
        self.fields["teacher_course"].choices = list(teacher_courses)
        if locked_department:
            self.fields["department"].initial = locked_department
            self.fields["department"].widget = forms.HiddenInput()

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        if role in {User.Role.HEAD, User.Role.STUDENT} and not cleaned.get("department"):
            self.add_error("department", "Choose the department for this account.")
        if role == User.Role.TEACHER and not cleaned.get("teacher_course"):
            self.add_error("teacher_course", "Choose at least one course for this teacher.")
        if role == User.Role.DEAN and not cleaned.get("faculty"):
            self.add_error("faculty", "Choose the faculty for this dean account.")
        return cleaned


class AccountEditForm(forms.Form):
    username = forms.CharField(max_length=150, label="Username")
    first_name = forms.CharField(max_length=150, required=False, label="First name")
    last_name = forms.CharField(max_length=150, required=False, label="Last name")
    email = forms.EmailField(required=False, label="Email address")
    role = forms.ChoiceField(label="Account role")
    department = forms.ModelChoiceField(queryset=Department.objects.none(), required=False, label="Department")
    faculty = forms.ModelChoiceField(queryset=Faculty.objects.none(), required=False, label="Faculty")
    teacher_course = forms.MultipleChoiceField(
        required=False,
        choices=(),
        label="Courses to teach",
        help_text="Choose one or more courses from a single department.",
        widget=forms.SelectMultiple(attrs={"size": 8}),
    )

    def __init__(self, *args, instance, allowed_roles=(), departments=None, faculties=None,
                 teacher_courses=(), teacher_course_initial=None, **kwargs):
        initial = {
            "username": instance.username,
            "first_name": instance.first_name,
            "last_name": instance.last_name,
            "email": instance.email,
            "role": instance.role,
            "department": instance.department_id,
            "faculty": instance.faculty_id,
            "teacher_course": teacher_course_initial or [],
        }
        initial.update(kwargs.pop("initial", {}))
        super().__init__(*args, initial=initial, **kwargs)
        self.instance = instance
        self.fields["username"].validators = User._meta.get_field("username").validators
        self.fields["role"].choices = [(role, User.Role(role).label) for role in allowed_roles]
        self.fields["department"].queryset = departments if departments is not None else Department.objects.none()
        self.fields["faculty"].queryset = faculties if faculties is not None else Faculty.objects.none()
        self.fields["teacher_course"].choices = list(teacher_courses)

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.exclude(pk=self.instance.pk).filter(username=username).exists():
            raise forms.ValidationError("A user with that username already exists.")
        return username

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        if role == User.Role.DEAN and not cleaned.get("faculty"):
            self.add_error("faculty", "Choose the faculty for this Dean account.")
        if role == User.Role.HEAD and not cleaned.get("department"):
            self.add_error("department", "Choose the department for this Department Head account.")
        if role == User.Role.TEACHER and not cleaned.get("teacher_course"):
            self.add_error("teacher_course", "Choose at least one course for this Teacher account.")
        return cleaned


class StudentDepartmentForm(forms.Form):
    department = forms.ModelChoiceField(queryset=Department.objects.none(), label="Assigned department")

    def __init__(self, *args, departments=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = departments if departments is not None else Department.objects.none()


class FacultyForm(forms.ModelForm):
    class Meta:
        model = Faculty
        fields = ("name", "slug", "summary")
        labels = {"name": "Faculty name", "slug": "URL slug", "summary": "Description"}
        widgets = {"summary": forms.Textarea(attrs={"rows": 8, "class": "rich-text-fallback"})}


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ("faculty", "name", "slug", "offers_bachelors", "offers_masters", "summary")
        labels = {"faculty": "Faculty", "name": "Department name", "slug": "URL slug",
                  "offers_bachelors": "Offers bachelor's programs", "offers_masters": "Offers master's programs",
                  "summary": "Description"}
        widgets = {"summary": forms.Textarea(attrs={"rows": 8, "class": "rich-text-fallback"})}

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("offers_bachelors") and not cleaned.get("offers_masters"):
            raise forms.ValidationError("Select at least one degree program for this department.")
        return cleaned


class DepartmentEditForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ("faculty", "name", "offers_bachelors", "offers_masters", "summary")
        labels = {"faculty": "Faculty", "name": "Department name",
                  "offers_bachelors": "Offers bachelor's programs", "offers_masters": "Offers master's programs",
                  "summary": "Description"}
        widgets = {"summary": forms.Textarea(attrs={"rows": 8, "class": "rich-text-fallback"})}

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("offers_bachelors") and not cleaned.get("offers_masters"):
            raise forms.ValidationError("Select at least one degree program for this department.")
        return cleaned


class CourseForm(forms.ModelForm):
    academic_period = forms.ChoiceField(label="Academic year")

    class Meta:
        model = Course
        fields = ("course_code", "title", "credits", "academic_period", "description", "is_published")
        labels = {"course_code": "Course code", "title": "Course title", "credits": "Credits",
                  "description": "Course description", "is_published": "Publish now"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ordinal = {1: "1st", 2: "2nd"}
        choices = [
            (f"{year}:{semester}", f"{year_label.title()} {ordinal[semester]} Semester")
            for year, year_label in Course.Year.choices
            for semester, _ in Course.Semester.choices
        ]
        self.fields["academic_period"].choices = choices
        self.initial.setdefault(
            "academic_period", f"{self.instance.year or Course.Year.FIRST}:{self.instance.semester or Course.Semester.FIRST}"
        )

    def save(self, commit=True):
        course = super().save(commit=False)
        year, semester = self.cleaned_data["academic_period"].split(":", maxsplit=1)
        course.year = int(year)
        course.semester = int(semester)
        if commit:
            course.save()
            self.save_m2m()
        return course


class LessonForm(forms.Form):
    title = forms.CharField(max_length=200, label="Lecture title")
    position = forms.IntegerField(min_value=1, label="Lecture number")
    content_html = forms.CharField(widget=forms.Textarea(attrs={"rows": 12, "id": "id_content_html", "class": "rich-text-fallback"}), label="Lecture content")


class LessonQuestionForm(forms.Form):
    prompt = forms.CharField(max_length=500, label="Question")
    kind = forms.ChoiceField(choices=(("mcq", "Multiple choice"), ("short", "Short answer")), label="Question type")
    choice_1 = forms.CharField(max_length=300, required=False, label="Option 1", widget=forms.TextInput(attrs={"placeholder": "Option 1"}))
    choice_2 = forms.CharField(max_length=300, required=False, label="Option 2", widget=forms.TextInput(attrs={"placeholder": "Option 2"}))
    choice_3 = forms.CharField(max_length=300, required=False, label="Option 3", widget=forms.TextInput(attrs={"placeholder": "Option 3"}))
    choice_4 = forms.CharField(max_length=300, required=False, label="Option 4", widget=forms.TextInput(attrs={"placeholder": "Option 4"}))
    correct_answer = forms.CharField(max_length=500, label="Expected answer", widget=forms.TextInput(attrs={"placeholder": "Enter the answer students must submit"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound and self.data.get(self.add_prefix("kind")) == "mcq":
            self.fields["correct_answer"].label = "Correct option"
            self.fields["correct_answer"].widget.attrs["placeholder"] = "Enter one of the options exactly"

    def clean(self):
        cleaned = super().clean()
        options = [cleaned.get(f"choice_{number}", "").strip() for number in range(1, 5)]
        options = [option for option in options if option]
        answer = cleaned.get("correct_answer", "").strip()
        if cleaned.get("kind") == "mcq":
            cleaned["choice_list"] = options
            if len(options) < 2:
                self.add_error(None, "A multiple-choice question needs at least two options.")
            if len(set(options)) != len(options):
                self.add_error(None, "Each multiple-choice option must be unique.")
            if answer and answer not in options:
                self.add_error("correct_answer", "Choose one of the entered options as the correct answer.")
        else:
            cleaned["choice_list"] = []
        return cleaned


LessonQuestionFormSet = formset_factory(
    LessonQuestionForm, extra=1, min_num=1, validate_min=True, can_delete=True, absolute_max=10000,
)


class ClassTestForm(forms.Form):
    title = forms.CharField(max_length=200, label="Test title")
    after_lesson = forms.ChoiceField(label="Availability", choices=())

    def __init__(self, *args, lesson_count=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["after_lesson"].choices = [(0, "Available immediately")] + [
            (number, f"After lecture {number}") for number in range(1, lesson_count + 1)
        ]


class TestQuestionForm(forms.Form):
    prompt = forms.CharField(max_length=600, label="Question")
    kind = forms.ChoiceField(choices=(
        ("mcq", "Multiple choice"),
        ("short", "Short answer"),
        ("long", "Long answer"),
        ("file", "File upload"),
    ), label="Question type")
    choice_1 = forms.CharField(max_length=300, required=False, label="Option 1", widget=forms.TextInput(attrs={"placeholder": "Option 1"}))
    choice_2 = forms.CharField(max_length=300, required=False, label="Option 2", widget=forms.TextInput(attrs={"placeholder": "Option 2"}))
    choice_3 = forms.CharField(max_length=300, required=False, label="Option 3", widget=forms.TextInput(attrs={"placeholder": "Option 3"}))
    choice_4 = forms.CharField(max_length=300, required=False, label="Option 4", widget=forms.TextInput(attrs={"placeholder": "Option 4"}))
    correct_answer = forms.CharField(max_length=500, required=False, label="Correct option", widget=forms.TextInput(attrs={"placeholder": "Enter one option exactly"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound and self.data.get(self.add_prefix("kind")) == "short":
            self.fields["correct_answer"].label = "Expected short answer"
            self.fields["correct_answer"].widget.attrs["placeholder"] = "Enter the expected answer"

    def clean(self):
        cleaned = super().clean()
        options = [cleaned.get(f"choice_{number}", "").strip() for number in range(1, 5)]
        options = [option for option in options if option]
        if cleaned.get("kind") == "mcq":
            cleaned["choice_list"] = options
            answer = cleaned.get("correct_answer", "").strip()
            if len(options) < 2:
                self.add_error(None, "A multiple-choice question needs at least two options.")
            if len(set(options)) != len(options):
                self.add_error(None, "Each multiple-choice option must be unique.")
            if not answer or answer not in options:
                self.add_error("correct_answer", "Choose one of the entered options as the correct answer.")
        elif cleaned.get("kind") == "short":
            cleaned["choice_list"] = []
            if not cleaned.get("correct_answer", "").strip():
                self.add_error("correct_answer", "Enter the expected short answer.")
        else:
            cleaned["choice_list"] = []
            cleaned["correct_answer"] = ""


TestQuestionFormSet = formset_factory(
    TestQuestionForm, extra=1, min_num=1, validate_min=True, can_delete=True, absolute_max=10000,
)
