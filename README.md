# Mikhail Online University

A Django learning platform for exploring university faculties, departments, courses, and assessments.

## Quick start

From the project directory, run:

```bash
./bootstrap.sh
./manage.py setup_university
./manage.py runserver
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The setup command creates the catalogue, sample Physics courses, demo accounts, and department databases. It is safe to run again.

`bootstrap.sh` prepares the virtual environment and installs the pinned dependencies. `manage.py runserver` serves CSS and JavaScript for local development. Do not use Django's development server for a public deployment.

## Demo accounts

All demo accounts use `University2026!` as the local development password.

| Username | Role | Scope |
| --- | --- | --- |
| `admin` | Administrator | All faculties and departments |
| `dean` | Faculty Dean | Science faculty |
| `depthead` | Department Head | Physics |
| `teacher` | Teacher | Physics |
| `student` | Student | Physics |

Set a different password during setup with:

```bash
./manage.py setup_university --password 'your-local-password'
```

Change demo passwords before sharing the environment.

## Features

- Browse faculties, departments, and courses by year and semester.
- Enroll in courses, complete lecture questions, submit class tests, and track progress.
- Manage accounts by role: Administrator, Faculty Dean, Department Head, Teacher, and Student.
- Edit the public About and Contact pages; review submitted contact messages.
- Create rich-text lectures, questions, tests, and faculty or department descriptions.

Staff can manage accounts and courses within their assigned scope. Students can enroll in published courses from their assigned department.

## Data and migrations

The central `university.sqlite3` database stores accounts, faculties, departments, and public site content. Each department has a separate SQLite database in `department_databases/` for courses, enrollments, lessons, assessments, and progress.

After changing learning models or adding departments, apply migrations with:

```bash
./manage.py migrate
./manage.py migrate_department_databases
```

## Logs and uploads

- Application errors are recorded in `logs/errors.log` and retained for 10 days.
- Class-test uploads are private and limited to 10 MB per file.
- Expired logs can be cleared with `./manage.py clear_expired_logs`.

## Production notes

The project keeps `DEBUG` disabled. Before deployment, configure a secret key, allowed hosts, HTTPS, a production database, and a static-file server. Then run:

```bash
./manage.py check --deploy
```

Example environment settings:

```bash
DJANGO_SECRET_KEY='use-a-secret-from-your-secret-manager'
DJANGO_ALLOWED_HOSTS='your-domain.example,www.your-domain.example'
DJANGO_HTTPS=1
```

Enable `DJANGO_HTTPS` only after HTTPS is working at the public domain. The included SQLite-per-department setup is intended for local development and demonstrations.

## Project layout

| Path | Purpose |
| --- | --- |
| `learning/` | Models, views, forms, and management commands |
| `university/` | Django settings and URL configuration |
| `templates/` | HTML templates |
| `static/` | CSS and JavaScript |
| `department_databases/` | Department learning data |
