# Sprint Setup & Team Work Plan

## Create the Pull Request

Go here: https://bitbucket.org/curtincomputingprojects/dubai-t1-team-1/pull-requests/new?source=feature/arham-django-base

Create a PR:
- From: `feature/arham-django-base`
- To: `dev`
- Title: `feat: Django base with API docs, health endpoint, CORS`
- Description:
```
Backend foundation:
- Django 5.2 LTS 
- Swagger docs at /api/docs/
- Health check at /api/health/
- CORS enabled for dev
- Setup guide in docs/backend_setup.md

Everyone can start building on this now.
```

When merging:
- Use **Merge commit** (not squash)
- Check "Delete branch after merge"

---

## Getting Everyone on the Same Page

Tell Krish, Hanifa, Mohib, Hamza to do this:

```bash
# Get the latest code
git checkout dev
git pull origin dev

# Go to backend folder
cd backend

# Create virtual environment
python -m venv venv

# Activate it
# Windows:
.\venv\Scripts\Activate.ps1

# Mac/Linux:
source venv/bin/activate

# Install everything
pip install -r requirements.txt

# Set up database
python manage.py migrate

# Start server
python manage.py runserver
```

Check it works:
- http://127.0.0.1:8000/api/health/ (should say "ok")
- http://127.0.0.1:8000/api/docs/ (should show Swagger UI)

Full guide is in `docs/backend_setup.md`

---

## Next: Create the Apps Structure

After the PR merges, Arham needs to create the folder structure. From `backend/`:

```bash
# Create apps folder
mkdir apps

# Create each app
python manage.py startapp apps.accounts
python manage.py startapp apps.catalog
python manage.py startapp apps.circulation
python manage.py startapp apps.holds
python manage.py startapp apps.fines

# Then update settings.py to add these to INSTALLED_APPS
```

This becomes its own PR: `feature/arham-app-structure` → `dev`

---

## Who Does What (Sprint Work)

### Mohib - Start Here (Models)
- Branch: `feature/mohib-core-models`
- Job: Build the database models for all apps
- Needs: Nothing (start right away)
- Unblocks: Everyone else

### Hamza - Login/Auth
- Branch: `feature/hamza-auth-m1`
- Job: 
  - Login endpoint (get token)
  - Refresh token endpoint
  - `/api/me` (show current user)
- Needs: Mohib's models first

### Krish - Search & Books
- Branch: `feature/krish-catalog-m1`
- Job:
  - `/api/catalog/search?q=...` (search for books)
  - `/api/catalog/books/{id}` (get one book)
  - Just reading data (no changes yet)
- Needs: Mohib's models first

### Hanifa - Borrow/Return
- Branch: `feature/hanifa-circulation-m1`
- Job:
  - `/api/loans/borrow` (borrow a book)
  - `/api/loans/me` (see my loans)
- Needs: Mohib + Hamza done first

### Navin & Shrey
- Working on frontend stuff
- Will start once auth + search endpoints work

---

## Rules (Important!)

- Everyone has their own branch - never push to dev or main
- Use Pull Requests for everything
- One person, one feature, one branch
- Merge using merge commit (keeps history clean)
- Ask for review before merging

---

## Summary

1. Arham opens PR to dev (Django foundation)
2. Everyone pulls and tests
3. Arham creates app structure (another PR)
4. Mohib starts on models
5. Everyone else waits then builds on top

Let's go! 🚀
