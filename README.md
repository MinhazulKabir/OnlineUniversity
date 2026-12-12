# Mikhail Online University

A responsive Django learning platform with faculty, department, course, lecture, assessment, and staff account workflows. The interface is in English; users can enter lecture, course, and answer content in any language.

## Runtime

As of **December 12, 2026**, the latest stable releases used by this project are Python **3.15.3** and Django **6.1.4**. See the [official Python 3.15.3 release](https://www.python.org/downloads/release/python-3153/) and [Django download page](https://www.djangoproject.com/download/).

This checkout targets macOS and pins its runtime in `.python-version` and its Python packages in `requirements.txt`.

## Quick start

From the project directory:

```bash
./bootstrap.sh
./manage.py setup_university
./manage.py runserver --insecure
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The Django admin is at [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).

`runserver --insecure` is used only for local development so Django can serve static files while `DEBUG` stays off. Do not use Django's development server for a public deployment. `bootstrap.sh` downloads the official Python 3.15.3 macOS package when that exact version is not installed under `~/.local/frameworks`, verifies its SHA-256 checksum and Apple package signature, creates a clean `.venv`, and installs the pinned requirements. It does not change the system Python. `manage.py` uses the project virtual environment automatically when it exists.

`setup_university` is safe to run again for local development. It migrates the central database, creates the faculty and department catalogue, creates demo accounts, seeds the Physics sample courses, and creates/migrates one SQLite database per department.

## Demo accounts

All demo accounts use the local-development password `University2026!`.

| Username | Role | Scope |
| --- | --- | --- |
| `admin` | Administrator | All faculties and departments |
| `dean` | Faculty Dean | Science faculty |
| `depthead` | Department Head | Physics |
| `teacher` | Teacher | Physics |
| `student` | Student | Physics; enrolled in courses as needed |

Change demo passwords before sharing a development environment. The setup command can reset them with:

```bash
./manage.py setup_university --password 'choose-a-local-password'
```

## Roles and account workflows

- Public registration always creates a Student account with no department assigned.
- Admins can create Dean, Department Head, Teacher, and Student accounts. Creating or editing a Teacher account allows one or more courses from a single department; the selected courses determine the teacher's department and each course stores the teacher assignment.
- Admins can create faculties, departments, and department-scoped courses from the custom admin panel.
- Deans can create Department Head, Teacher, and Student accounts within their faculty.
- Department Heads can create Teacher and Student accounts within their department.
- Teachers can create Student accounts within their department.
- Admin, Dean, Department Head, and Teacher accounts can assign or reassign students within their permitted department scope.
- Admins can edit and delete all accounts. Deans and Department Heads can manage non-admin accounts in their scope; Teachers can edit and delete student accounts in their department. Authorized staff can change account roles within their permission level. Changing a Teacher's role or course also updates the course instructor assignment. Deleting an account removes its course progress/submissions and clears any course instructor references.
- The account management page shows up to two staff cards per role, with a **See more** link to the complete role directory. Department cards show the student count; opening one shows that department's student cards, including edit, delete, and department assignment controls when permitted.
- Students can enroll only in published courses from their assigned department. Staff can also enroll in courses and record learning progress.
- Admin, Dean, and Department Head accounts have separate custom panels under `/management/admin/`, `/management/dean/`, and `/management/department-head/`. Staff pages use a dedicated management layout separate from the public website. Teachers use the teaching workspace for their department.
- About Us and Contact Us are separate public pages at `/about/` and `/contact/`. Administrators edit their titles and rich-text content from **Admin panel → Site pages** (`/management/site-pages/`). Contact form submissions are stored centrally and reviewed from **Contact messages** (`/management/contact-messages/`).
- A student with an assigned department is redirected straight to that department after login and cannot browse other departments. New students see an assignment notice until staff assigns their department.
- Admins choose whether each department offers Bachelor's programs, Master's programs, or both. The faculty page shows it in each matching section.

## Learning workflow

1. The public home page lists all faculties and shows each faculty head. The selected faculty page groups department cards under Bachelor's and Master's programs, including the department head and course count.
2. Choose a department, then browse four-column course cards by first, second, third, or fourth year. Each card shows its semester, instructor, credits, and lecture count. Course creation offers both semesters for all four years, and stores the year and semester separately.
3. Enroll in a course to open its lectures and record progress.
4. Instructors create rich-text lectures with at least one required question. Add multiple-choice questions with up to four options in a two-by-two layout, or short-answer questions; students must answer every question correctly before the lecture is marked complete.
5. Instructors can create a class test at any time, make it available immediately or after any lecture, and add as many multiple-choice, short-answer, long-answer, or optional file-upload questions as needed (up to Django's 10,000-form safety limit). Multiple-choice questions use four separate options in a two-by-two layout. Students write long answers in the Quill rich-text editor; submitted rich text is sanitized before storage. Class-test numbers are assigned sequentially and independently from lecture numbers.
6. A course is marked complete after all its lectures are completed.

Teaching dashboards show each course in its own card with links to the course, lecture creation, and class-test creation. Cards use a subtle hover lift and disable motion for visitors who request reduced motion.

Faculty and department descriptions use a rich-text editor and are shown on their public detail pages. Catalogue cards keep the descriptions hidden. Admins can edit or delete faculties and departments from the custom management panel; deleting a faculty also removes its department databases.

The Physics catalogue includes `PH 101 Mechanics and Properties of Matter`, `PH 102 Thermal Physics`, `PH 103 Electricity and Magnetism`, and `PH 104 Waves and Oscillations`, each worth three credits.

## Department databases

Each department has its own SQLite file under `department_databases/`, named after the department slug. Course, enrollment, lecture, assessment, progress, and submission data are kept in that department database. Faculty/department catalogue records and user accounts are stored in the central `university.sqlite3`. Learning records store the central user ID as an integer because Django does not support foreign keys across these separate databases.

Public site pages and contact-form messages are also stored in the central `university.sqlite3`; they are not duplicated across department databases.

When adding a department or after changing learning models, create/apply the department databases with:

```bash
./manage.py migrate
./manage.py migrate_department_databases
```

The SQLite-per-department setup is intended for local development and demonstration. For production, provision and back up isolated PostgreSQL databases and update `learning/database.py` to use the deployment's database credentials.

## Logs and uploads

Django and application errors are written to `logs/errors.log` with a timestamp, severity, and logger name. The log handler clears the current log after its 10-day retention period when the next log event is written. To guarantee periodic cleanup even if the application receives no errors, schedule this command daily:

```bash
./manage.py clear_expired_logs
```

Class-test uploads are stored outside public media storage in `private_uploads/` and are limited to 10 MB per file. Access is checked before a submitted file can be downloaded.

## Security and production setup

The project hard-disables `DEBUG`, including local runs, so an environment variable cannot switch on traceback pages. It generates a random 512-bit Django secret in the ignored `.django_secret_key` file for this local checkout; production must provide a private `DJANGO_SECRET_KEY` through the hosting environment or secret manager. Do not commit that key or the demo passwords.

When an unexpected error occurs, public requests receive a simple branded error page with no exception, SQL, setting, file path, or traceback details. HTTP 400, 403, 404, and 500 responses use the same safe presentation. Detailed failures are written to `logs/errors.log`, which retains entries for 10 days. Content Security Policy blocks inline scripts and limits scripts, forms, frames, and resources to the configured origins. Session and CSRF cookies are HTTP-only/SameSite protected, MIME sniffing is disabled, and framing is denied.

For a TLS-enabled production deployment, configure at least:

```bash
DJANGO_SECRET_KEY='a-long-random-secret-from-your-secret-manager'
DJANGO_ALLOWED_HOSTS='your-domain.example,www.your-domain.example'
DJANGO_HTTPS=1
```

`DJANGO_HTTPS=1` enables HTTPS redirects, secure session/CSRF cookies, and one-year HSTS by default. Only set it after the site is reachable over HTTPS. If TLS ends at a reverse proxy, set `DJANGO_TRUST_PROXY_TLS=1` only when the proxy overwrites `X-Forwarded-Proto` and blocks direct public access to Django. Set `DJANGO_HSTS_SUBDOMAINS=1` only when every subdomain is permanently HTTPS-enabled. Set `DJANGO_HSTS_PRELOAD=1` only when you intend to meet browser preload requirements for the whole domain and its subdomains. Before deployment, run `./manage.py check --deploy`, configure TLS at the reverse proxy, serve collected static files, back up databases, and replace demo passwords. Quill 1.3.7 and Google Fonts are loaded from CDNs, so those assets require a network connection in the browser.

## Project structure

- `university/` — Django configuration, URL routing, ASGI, and WSGI
- `learning/` — roles, account workflows, university catalogue, learning models, views, and management commands
- `templates/learning/` — English responsive pages and management panels
- `static/css/site.css` — responsive visual design
- `department_databases/` — isolated department SQLite databases
- `logs/` — rotating/retained application error log
