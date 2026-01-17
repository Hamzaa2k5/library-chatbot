# Backend Setup Guide

This guide helps team members set up the Django backend for local development.

## Prerequisites

- Python 3.10+
- Git
- Windows PowerShell or Linux/Mac terminal

## Setup Instructions

### 1. Navigate to Backend Directory

```bash
cd backend
```

### 2. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**If activation is blocked (Windows):**
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\venv\Scripts\Activate.ps1
```

**Linux/Mac:**
```bash
python -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Run Migrations

```bash
python manage.py migrate
```

This creates the SQLite database and applies all initial migrations.

### 5. Start Development Server

```bash
python manage.py runserver
```

The server will start at `http://127.0.0.1:8000/`

### 6. Access API Documentation

Open your browser and navigate to:

- **Swagger UI**: http://127.0.0.1:8000/api/docs/
- **Health Check**: http://127.0.0.1:8000/api/health/
- **Admin Panel**: http://127.0.0.1:8000/admin/

## Project Structure

```
backend/
├── config/              # Main project configuration
│   ├── settings.py     # Django settings
│   ├── urls.py         # URL routing
│   └── wsgi.py         # WSGI config
├── health/             # Health check app
│   ├── views.py        # API views
│   ├── urls.py         # App URLs
│   └── models.py       # Database models
├── manage.py           # Django management script
├── requirements.txt    # Python dependencies (pinned versions)
├── venv/              # Virtual environment (DO NOT COMMIT)
└── db.sqlite3         # SQLite database (DO NOT COMMIT)
```

## Key Configuration

- **DEBUG**: True (development only)
- **CORS**: Enabled for all origins (development only)
- **API Base**: All endpoints start with `/api/`
- **Documentation**: Auto-generated Swagger docs at `/api/docs/`

## Deactivate Virtual Environment

When finished working:

```bash
deactivate
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `command not found: django-admin` | Ensure venv is activated |
| `Port 8000 already in use` | Change port: `python manage.py runserver 8001` |
| `ModuleNotFoundError` | Reinstall deps: `pip install -r requirements.txt` |

## Resources

- [Django 5.2 Docs](https://docs.djangoproject.com/en/5.2/)
- [Django REST Framework](https://www.django-rest-framework.org/)
- [drf-spectacular](https://drf-spectacular.readthedocs.io/)
