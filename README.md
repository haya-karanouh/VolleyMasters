# VolleyMasters

VolleyMasters is a Django web application for managing volleyball club operations in one place. It combines roster management, scheduling, attendance, announcements, chat, payments, lineup visualization, and player development tools into a role-based platform for admins, coaches, players, and parents.

## What the app does

VolleyMasters helps a volleyball club manage:
- player and team records
- coach scheduling and court bookings
- attendance tracking
- match planning and lineup visualization
- player statistics
- team announcements
- parent payment tracking
- simple in-app messaging
- SmartTrain development insights and editable training plans

## Main features

- Role-based access for `Admin`, `Coach`, `Player`, `Parent`, and `Pending`
- Pending approval flow for newly registered users
- Admin panel for user approval, role assignment, team creation, and court management
- Players & Roster with linked profile pictures and team-specific access
- Dashboard with role-aware statistics and upcoming games
- Booking calendar with weekly visual schedule and availability
- Attendance management by team and date
- Team announcements with unread count on `Team News`
- Court visualization for game lineups
- Player statistics viewing and coach/admin stat updates
- Parent payments portal plus admin payment validation
- Chat system with role-controlled access
- SmartTrain coach/admin analysis and editable training plan generation
- Demo data seeding command for presentation-ready content

## Technologies used

- Python
- Django `6.0.3`
- SQLite
- Pillow
- HTML templates
- CSS
- JavaScript (light frontend interactions only)

## Project structure

```text
mysite1/
├── manage.py
├── requirements.txt
├── db.sqlite3
├── Dockerfile
├── entrypoint.sh
├── media/
│   └── profile_pictures/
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
│   ├── middleware.py
│   ├── context_processors.py
│   ├── management/
│   │   └── commands/
│   │       ├── seed_demo_data.py
│   │       └── seed_demo_users.py
│   ├── migrations/
│   ├── static/
│   │   └── myapp1/
│   └── templates/
│       └── myapp1/
├── volleyapp/
└── volleysite/
```

### Notes on the apps

- `myapp1` is the active app used by the current platform.
- `volleyapp` exists in the repository, but it is not the main working app for the current project flow.
- `volleysite/` also exists in the repository, but the active Django settings currently used by `manage.py` are:
  - `mysite1.settings`

## Requirements

This project already includes a `requirements.txt` file:

```txt
asgiref==3.11.1
Django==6.0.3
sqlparse==0.5.5
Pillow
```

## How to run locally

This project’s `manage.py` file is in the repository folder:

```text
mysite1/manage.py
```

So after cloning the repo, make sure you run all Django commands from inside the `mysite1` folder.

### Step 1. Clone the repository

```bash
git clone <your-repository-url>
```

### Step 2. Open the project folder

```bash
cd <your-cloned-repo-folder>/mysite1
```

Example:

```bash
cd VolleyMasters/mysite1
```

### Step 3. Create a virtual environment

On macOS/Linux:

```bash
python3 -m venv .venv
```

On Windows:

```bash
python -m venv .venv
```

### Step 4. Activate the virtual environment

On macOS/Linux:

```bash
source .venv/bin/activate
```

On Windows Command Prompt:

```bash
.venv\Scripts\activate
```

On Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### Step 5. Install dependencies

```bash
pip install -r requirements.txt
```

### Step 6. Run database migrations

```bash
python manage.py migrate
```

If you are actively developing models and need to create new migrations too:

```bash
python manage.py makemigrations
python manage.py migrate
```

### Step 7. Create demo accounts or full demo data

If you only want the four default demo login accounts, run:

```bash
python manage.py seed_demo_users
```

If you want a more complete demo environment with teams, players, bookings, announcements, attendance, games, payments, and demo avatars, run:

```bash
python manage.py seed_demo_data
```

To fully reset and recreate demo content:

```bash
python manage.py seed_demo_data --reset-demo
```

### Step 8. (Optional) Create a superuser

If you want your own Django admin-style account in addition to the seeded demo users:

```bash
python manage.py createsuperuser
```

### Step 9. Start the Django development server

```bash
python manage.py runserver
```

### Step 10. Open the website

Local URL:

```text
http://127.0.0.1:8000/
```

You can also try:

```text
http://localhost:8000/
```

## Demo accounts

To create or refresh the default demo accounts, run:

```bash
python manage.py seed_demo_users
```

This command safely creates or updates the following users and resets their passwords to:

```text
DemoPass123!
```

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

The command is idempotent, so it is safe to run multiple times.

### Full demo data option

If you want the demo accounts plus populated demo content, run:

```bash
python manage.py seed_demo_data
```

This creates:
- teams
- players
- coaches
- parents
- bookings
- announcements
- attendance sessions
- games
- payments
- demo avatars

## Role notes for the demo

### Admin

Admin users can:
- approve pending users
- assign roles
- link users to players
- create teams
- create courts
- manage court availability
- access the payments admin dashboard
- access coach-level operational tools

Admin does not currently participate in chat by design.

### Coach

Coach users can:
- manage bookings
- create announcements
- manage attendance
- update player statistics
- manage lineups in court visualization
- create and manage games
- use SmartTrain
- review drill suggestions

### Player

Player users can:
- view their own dashboard statistics
- read announcements
- view practice schedule
- access chat
- view upcoming lineups through upcoming games

Players cannot access coach/admin management tools.

### Parent

Parent users can:
- view the linked player’s team context
- access payments
- read announcements
- view upcoming lineups
- use restricted direct chat with the appropriate coach

Parents do not access team operations tools such as attendance, booking creation, or SmartTrain.

## Authentication and approval flow

- New signups are created with the `Pending` role.
- Pending users are redirected to a waiting approval page after login.
- An admin must assign a real role before the user can access the normal platform.

## Common development commands

Run the test suite:

```bash
python manage.py test
```

Run Django system checks:

```bash
python manage.py check
```

Open Django shell:

```bash
python manage.py shell
```

## Troubleshooting

### 1. `ModuleNotFoundError` or Django import errors

Make sure your virtual environment is activated and dependencies are installed:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. `AttributeError` when running the server

If you recently pulled changes, apply migrations and rerun checks:

```bash
python manage.py migrate
python manage.py check
```

### 3. `unable to open database file`

Make sure you are running commands from the project root where `manage.py` lives:

```bash
cd mysite1
python manage.py runserver
```

Also confirm that `db.sqlite3` exists and is writable.

### 4. Images or profile pictures do not appear

Make sure:
- `MEDIA_URL` and `MEDIA_ROOT` are configured
- the image exists under `media/profile_pictures/`
- the user or linked profile actually has a stored picture

### 5. A new user logs in but cannot access the app

This is expected if the user is still `Pending`. An admin must approve and assign a real role.

### 6. Demo users do not work

Run:

```bash
python manage.py seed_demo_users
```

If you also want the full seeded environment:

```bash
python manage.py seed_demo_data
```

### 7. SmartTrain, Attendance, or Booking features are missing from the menu

This is usually role-based behavior, not a bug. Those features are intentionally restricted to Coach/Admin roles.

### 8. Duplicate jersey numbers are rejected

This is expected. Jersey numbers are unique per team in the active app.

## Demo/scope notes

Some features are intentionally simulated for demo scope rather than full production integrations:

- SmartTrain uses structured recommendation logic instead of a real external AI API
- AI booking suggestions are heuristic recommendations based on availability and timing
- AI drill review is a simple generated drill workflow
- Payments are simulated and do not use a real payment gateway
- Chat is request/response based, not real-time WebSocket chat

This is a valid scope decision for an academic/demo project and still demonstrates the intended workflows clearly.

## Future improvements

- Real-time chat with WebSockets and Django Channels
- Real payment gateway integration
- More advanced SmartTrain analytics
- Drag-and-drop lineup management
- Better notifications center
- File attachments in chat and announcements
- Match statistics history and charts
- More polished mobile responsiveness across all pages
- Better separation of legacy and active app code in the repository

## Docker

The repository includes a `Dockerfile` and `entrypoint.sh`.

Build:

```bash
docker build -t volleymasters .
```

Run:

```bash
docker run -p 8000:8000 volleymasters
```

The current entrypoint runs:
- `python manage.py makemigrations`
- `python manage.py migrate`
- `python manage.py runserver 0.0.0.0:8000`

## Final note

For the current codebase, focus your development and demo work on:
- `myapp1`
- `mysite1/settings.py`
- `mysite1/urls.py`

These are the files and app structure that drive the current VolleyMasters platform.
