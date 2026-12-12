from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, call_command

from learning.database import configure_department_database
from learning.models import Course, Department, Faculty, Lesson, LessonQuestion

CATALOG = {
    "science": ("Science", [
        ("Department of Physics", "physics"), ("Department of Mathematics", "mathematics"),
        ("Department of Chemistry", "chemistry"), ("Department of Statistics", "statistics"),
        ("Department of Theoretical Physics", "theoretical-physics"),
        ("Department of Biomedical Physics & Technology", "biomedical-physics-technology"),
        ("Department of Applied Mathematics", "applied-mathematics"),
        ("Department of Theoretical and Computational Chemistry", "theoretical-computational-chemistry"),
        ("Department of Botany", "botany"), ("Department of Zoology", "zoology"),
    ]),
    "arts": ("Arts", [("Department of Bangla", "bangla"), ("Department of English", "english"),
        ("Department of History", "history"), ("Department of Philosophy", "philosophy"),
        ("Department of Linguistics", "linguistics"), ("Department of Theatre and Performance Studies", "theatre-performance")]),
    "commerce": ("Commerce", [("Department of Accounting", "accounting"), ("Department of Management", "management"),
        ("Department of Finance", "finance"), ("Department of Marketing", "marketing"), ("Department of Banking and Insurance", "banking-insurance")]),
    "engineering": ("Engineering", [("Department of Computer Science and Engineering", "computer-science-engineering"),
        ("Department of Electrical and Electronic Engineering", "electrical-electronic-engineering"),
        ("Department of Civil Engineering", "civil-engineering"), ("Department of Mechanical Engineering", "mechanical-engineering"),
        ("Department of Biomedical Engineering", "biomedical-engineering")]),
    "social-sciences": ("Social Sciences", [("Department of Economics", "economics"),
        ("Department of Sociology", "sociology"), ("Department of Political Science", "political-science"),
        ("Department of International Relations", "international-relations"), ("Department of Anthropology", "anthropology")]),
    "business-studies": ("Business Studies", [("Department of Business Administration", "business-administration"),
        ("Department of Tourism and Hospitality Management", "tourism-hospitality-management")]),
    "law": ("Law", [("Department of Law", "law"), ("Department of Criminology", "criminology")]),
    "education": ("Education", [("Department of Educational Administration", "educational-administration"),
        ("Department of Educational Psychology", "educational-psychology")]),
    "fine-arts": ("Fine Arts", [("Department of Drawing and Painting", "drawing-painting"),
        ("Department of Graphic Design", "graphic-design"), ("Department of Sculpture", "sculpture")]),
}

class Command(BaseCommand):
    help = "Create the central catalogue, demo accounts, sample Physics courses, and isolated department databases."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="University2026!", help="Password for all demo accounts (change it after setup).")

    def handle(self, *args, **options):
        call_command("migrate", database="default", interactive=False, verbosity=0)
        departments = []
        for slug, (name, dept_list) in CATALOG.items():
            faculty, _ = Faculty.objects.get_or_create(slug=slug, defaults={"name": name})
            for dept_name, dept_slug in dept_list:
                department, _ = Department.objects.get_or_create(slug=dept_slug, defaults={
                    "faculty": faculty, "name": dept_name, "database_alias": f"dept_{dept_slug.replace('-', '_')}",
                })
                departments.append(department)

        physics = Department.objects.get(slug="physics")
        science = physics.faculty
        User = get_user_model()
        demo_specs = [
            ("admin", "Administrator", User.Role.ADMIN, science.id, physics.id, True),
            ("dean", "Faculty Dean", User.Role.DEAN, science.id, None, False),
            ("depthead", "Department Head", User.Role.HEAD, science.id, physics.id, False),
            ("teacher", "Physics Teacher", User.Role.TEACHER, science.id, physics.id, False),
            ("student", "Demo Student", User.Role.STUDENT, science.id, physics.id, False),
        ]
        for username, full_name, role, faculty_id, department_id, is_superuser in demo_specs:
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": full_name, "role": role, "faculty_id": faculty_id,
                "department_id": department_id, "is_staff": is_superuser, "is_superuser": is_superuser,
            })
            if created:
                user.set_password(options["password"])
                user.save()
            elif options["password"]:
                user.role, user.faculty_id, user.department_id = role, faculty_id, department_id
                user.is_staff, user.is_superuser = is_superuser, is_superuser
                user.set_password(options["password"])
                user.save()

        call_command("migrate_department_databases", verbosity=0)
        self._seed_physics_courses(physics, User.objects.get(username="teacher"))
        self.stdout.write(self.style.SUCCESS(f"Mikhail Online University ready: {len(departments)} departments, {len(departments)} department databases."))

    def _seed_physics_courses(self, department, teacher):
        alias = configure_department_database(department)
        samples = [
            ("PH 101", "Mechanics and Properties of Matter", 3),
            ("PH 102", "Thermal Physics", 3),
            ("PH 103", "Electricity and Magnetism", 3),
            ("PH 104", "Waves and Oscillations", 3),
        ]
        from learning.db_router import active_department_db
        token = active_department_db.set(alias)
        try:
            for code, title, credits in samples:
                Course.objects.get_or_create(course_code=code, defaults={"title": title, "credits": credits, "year": 1, "teacher_id": teacher.id})
            course = Course.objects.get(course_code="PH 101")
            lesson, created = Lesson.objects.get_or_create(course=course, position=1, defaults={
                "title": "Welcome to Physics", "content_html": "<h2>Introduction to mechanics</h2><p>Explore forces, motion, and the properties of matter. Read the lecture, then answer the questions below.</p>",
            })
            if not created:
                lesson.title = "Welcome to Physics"
                lesson.content_html = "<h2>Introduction to mechanics</h2><p>Explore forces, motion, and the properties of matter. Read the lecture, then answer the questions below.</p>"
                lesson.save(update_fields=["title", "content_html"])
            if created:
                LessonQuestion.objects.create(lesson=lesson, prompt="What is the SI unit of force?", kind="mcq", choices=["Newton", "Joule", "Watt"], correct_answer="Newton")
            else:
                question = lesson.questions.first()
                if question:
                    question.prompt = "What is the SI unit of force?"
                    question.kind = "mcq"
                    question.choices = ["Newton", "Joule", "Watt"]
                    question.correct_answer = "Newton"
                    question.save(update_fields=["prompt", "kind", "choices", "correct_answer"])
        finally:
            active_department_db.reset(token)
