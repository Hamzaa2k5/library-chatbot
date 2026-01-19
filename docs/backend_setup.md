# How to Set Up the Backend (for everyone)

Follow these steps to get the backend running on your computer.

## What You Need First

- Python 3.10 or higher
- Git
- Terminal (PowerShell on Windows, Terminal on Mac, any shell on Linux)

## Step 1: Go to Backend Folder

```bash
cd backend
```

## Step 2: Create Virtual Environment

This creates an isolated space for our project so Python packages don't conflict with other stuff.

**Windows:**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**If you get an error about scripts being blocked:**
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\venv\Scripts\Activate.ps1
```

**Mac/Linux:**
```bash
python -m venv venv
source venv/bin/activate
```

When it works, you should see `(venv)` at the start of your terminal line.

## Step 3: Install Packages

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

This downloads all the Django stuff and other packages we need.

## Step 4: Set Up Database

```bash
python manage.py migrate
```

This creates the database and sets up tables.

## Step 5: Start the Server

```bash
python manage.py runserver
```

The server starts at `http://127.0.0.1:8000/`

## Step 6: Test It

Open your browser:

- **API Docs (Swagger):** http://127.0.0.1:8000/api/docs/ 
  - You should see a Swagger UI with all the API endpoints
  
- **Health Check:** http://127.0.0.1:8000/api/health/
  - Should show `{"status": "ok"}`
  
- **Admin Panel:** http://127.0.0.1:8000/admin/
  - For managing data (we'll use this later)

If these all load, you're good! ✅

## Folder Layout

```
backend/
├── config/              # Settings for the whole project
│   ├── settings.py     # Django config
│   ├── urls.py         # Routes
│   └── wsgi.py         # Server stuff
├── health/             # Health check app
│   ├── views.py        # Endpoint code
│   ├── urls.py         # App routes
│   └── models.py       # Database tables
├── manage.py           # Command tool
├── requirements.txt    # List of packages
├── venv/              # Virtual env (don't commit this)
└── db.sqlite3         # Database file (don't commit this)
```

## Stop the Server

Press `Ctrl+C` in terminal

## Deactivate Virtual Environment

When you're done:

```bash
deactivate
```

## Common Problems

| Problem | Fix |
|---------|-----|
| `command not found: django-admin` | Make sure `(venv)` is showing in your terminal |
| Port 8000 is busy | Run: `python manage.py runserver 8001` instead |
| Missing package error | Run: `pip install -r requirements.txt` again |
| Database error | Run: `python manage.py migrate` again |

## Need More Info?

- [Django Docs](https://docs.djangoproject.com/en/5.2/)
- [Django REST Framework](https://www.django-rest-framework.org/)
- Ask Arham or the team!
