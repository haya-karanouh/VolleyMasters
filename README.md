# VolleyMasters

VolleyMasters is a Django web application for managing volleyball club operations in one place. It supports role-based workflows for administrators, coaches, players, and parents, covering areas such as roster management, court booking, attendance, announcements, payments, lineup visualization, and player development planning.

## Project Overview

The platform is organized around a single active Django app, `myapp1`, and uses SQLite for local development. The current implementation includes:

- role-based dashboards
- pending account approval for new signups
- team and player management
- court booking and schedule planning
- attendance tracking
- announcements and announcement read tracking
- parent payments
- lineup / court visualization
- SmartTrain planning tools
- simple in-platform chat

## Tech Stack

- Python
- Django 6.0.3
- SQLite
- Pillow
- HTML templates
- CSS
- lightweight JavaScript

## Project Structure

```text
mysite1/
├── manage.py
├── requirements.txt
├── docker-compose.yml
├── .dockerignore
├── db.sqlite3
├── media/
├── mysite1/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── myapp1/
│   ├── models.py
│   ├── views.py
│   ├── forms.py
│   ├── urls.py
│   ├── tests.py
│   ├── context_processors.py
│   ├── management/
│   │   └── commands/
│   │       ├── seed_demo_users.py
│   │       └── seed_demo_data.py
│   ├── migrations/
│   ├── static/
│   └── templates/
├── Dockerfile
└── entrypoint.sh
```

## Running the Project Locally

All Django commands should be run from the folder that contains `manage.py`.

### 1. Clone the repository

```bash
git clone https://github.com/haya-karanouh/VolleyMasters.git
```

### 2. Open the project folder

```bash
cd VolleyMasters/mysite1
```

### 3. Create a virtual environment

macOS / Linux:

```bash
python3 -m venv .venv
```

Windows:

```bash
python -m venv .venv
```

### 4. Activate the virtual environment

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows Command Prompt:

```bash
.venv\Scripts\activate
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Apply database migrations

```bash
python manage.py migrate
```

### 7. (Optional) Load sample accounts

If sample login accounts are needed for evaluation, run:

```bash
python manage.py seed_demo_users
```

If a fuller pre-populated dataset is preferred, run:

```bash
python manage.py seed_demo_data
```

To recreate the full seeded dataset from scratch:

```bash
python manage.py seed_demo_data --reset-demo
```

### 8. (Optional) Create a superuser

```bash
python manage.py createsuperuser
```

### 9. Start the Django development server

```bash
python manage.py runserver
```

### 10. Open the website

Local URL:

```text
http://127.0.0.1:8000/
```

## Run with Docker

All Docker commands should be run from the folder that contains `manage.py`, `Dockerfile`, and `docker-compose.yml`.

### 1. Open the project folder

```bash
cd VolleyMasters/mysite1
```

### 2. Build and start the website

```bash
docker compose up --build
```

What this does:
- builds the Django container from the local `Dockerfile`
- applies database migrations automatically on startup
- starts Django on `0.0.0.0:8000`

### 3. Open the website

```text
http://localhost:8000/
```

### 4. Run migrations manually inside Docker

If needed, open a new terminal in the same project folder and run:

```bash
docker compose exec web python manage.py migrate
```

### 5. Seed the demo users inside Docker

```bash
docker compose exec web python manage.py seed_demo_users
```

If a fuller demo dataset is preferred:

```bash
docker compose exec web python manage.py seed_demo_data
```

To reset and recreate the demo dataset:

```bash
docker compose exec web python manage.py seed_demo_data --reset-demo
```

### 6. Create a Django superuser inside Docker

```bash
docker compose exec web python manage.py createsuperuser
```

### 7. Stop the container

```bash
docker compose down
```

## Sample Accounts

If `python manage.py seed_demo_users` has been run, the following accounts are available:

### Admin

```text
demo.admin@volleymasters.test
DemoPass123!
```

### Coach

```text
coach.varsitya.1@volleymasters.test
DemoPass123!
```

### Player

```text
player.varsitya.1@volleymasters.test
DemoPass123!
```

### Parent

```text
parent.hala.haddad@volleymasters.test
DemoPass123!
```

## Role Access Summary

### Admin

- approves pending users
- assigns roles
- manages teams and courts
- accesses payment administration
- can use coach-level operational tools

### Coach

- manages bookings
- manages attendance
- creates announcements
- edits lineups and player-related operational data
- uses SmartTrain

### Player

- views personal/team information
- reads announcements
- views schedules and lineups
- uses chat where permitted

### Parent

- views linked player context
- reads announcements
- accesses payments
- uses restricted direct communication where permitted

## Troubleshooting

### Dependencies fail to install

Make sure the virtual environment is active before running:

```bash
pip install -r requirements.txt
```

### `manage.py` commands do not work

Confirm the terminal is inside:

```text
VolleyMasters/mysite1
```

That folder must contain `manage.py`.

### The site starts, but pages fail because migrations are missing

Run:

```bash
python manage.py migrate
python manage.py check
```

If using Docker, run:

```bash
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
```

### Sample accounts do not work

Run:

```bash
python manage.py seed_demo_users
```

If using Docker, run:

```bash
docker compose exec web python manage.py seed_demo_users
```

### Docker starts, but `localhost:8000` does not open

Check that the container is running:

```bash
docker compose ps
```

Then inspect the container logs:

```bash
docker compose logs web
```

If the container stopped because of a migration or import error, fix the issue and rebuild:

```bash
docker compose up --build
```

### Docker command not found

Make sure Docker Desktop or Docker Engine is installed and running before using:

```bash
docker compose up --build
```

If a fully populated dataset is also needed:

```bash
python manage.py seed_demo_data
```

### Images or uploaded profile pictures do not appear

Confirm that:

- `media/` exists
- the relevant user profile has a stored image
- Django is being run in local development mode with media serving enabled

### New users cannot access the platform immediately

This is expected. New signups are created with a `Pending` role and require admin approval before full platform access is granted.

## Notes

- The active application is `myapp1`.
- The current local development database is SQLite (`db.sqlite3`).
- The included seeding commands are safe for repeated use and are intended to simplify evaluation and local testing.
