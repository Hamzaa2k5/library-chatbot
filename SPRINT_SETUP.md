# PR Instructions & Team Onboarding

## Step 2: Create Pull Request on Bitbucket

**Go to:** https://bitbucket.org/curtincomputingprojects/dubai-t1-team-1/pull-requests/new?source=feature/arham-django-base

**Fill in:**
- **Source branch:** `feature/arham-django-base`
- **Destination branch:** `dev`
- **Title:** `feat: Django base with API docs, health endpoint, CORS`
- **Description:**
```
Milestone 1 foundation:
- Django 5.2 LTS with requirements.txt
- API documentation (Swagger) at /api/docs/
- Health check endpoint at /api/health/
- CORS enabled for development
- Backend setup guide in docs/backend_setup.md

Team can now proceed with parallel feature work.
```

**Before clicking "Create":**
- ✅ Merge strategy: Select **"Merge commit"** at merge time
- ✅ Check: "Delete branch after merge"

**Once approved and merged**, everyone needs to update their local dev:
```bash
git checkout dev
git pull origin dev
```

---

## Step 3: Team Onboarding - Send to Backend Team

**Message to send to Krish, Hanifa, Mohib, Hamza:**

### ✅ Backend Baseline Setup (Run this now)

The Django foundation is in `dev`. Get aligned:

```bash
# Update dev locally
git checkout dev
git pull origin dev

# Go to backend
cd backend

# Create virtual environment
python -m venv venv

# Activate it
# Windows PowerShell:
.\venv\Scripts\Activate.ps1

# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run database migrations
python manage.py migrate

# Start development server
python manage.py runserver
```

### Test Your Setup

Open browser:
- **Health check:** http://127.0.0.1:8000/api/health/
- **API docs:** http://127.0.0.1:8000/api/docs/

Both should load without errors ✅

### Documentation

Full setup guide: [docs/backend_setup.md](../../docs/backend_setup.md)

---

## Step 4: App Structure Decision

**Recommendation: Use `apps/` folder for organization**

This creates a cleaner structure as the project grows:

```
backend/
├── apps/
│   ├── accounts/      # User accounts, profiles
│   ├── catalog/       # Books, inventory, search
│   ├── circulation/    # Loans, returns
│   ├── holds/         # Book holds/reservations
│   └── fines/         # Fines and fees
├── config/
├── health/
├── manage.py
└── requirements.txt
```

**Benefits:**
- Clear separation of features
- Easier for 7 people to work in parallel without conflicts
- Scales well if project grows

---

## Step 5: Create App Structure (Arham - do this before assigning features)

Once your PR to dev is merged, run these from `backend/`:

```bash
# Create apps directory
mkdir apps

# Create each app (while in backend/)
python manage.py startapp apps.accounts
python manage.py startapp apps.catalog
python manage.py startapp apps.circulation
python manage.py startapp apps.holds
python manage.py startapp apps.fines

# Update settings.py INSTALLED_APPS to reference apps.* paths
```

Then create a new PR: `feature/arham-app-structure` → `dev` with the new apps.

---

## Sprint Work Assignment

Once app structure is merged, team branches:

### Mohib — Core Models (Most Urgent)
- **Branch:** `feature/mohib-core-models`
- **Task:** Create Django models for all apps (no business logic yet)
- **Depends on:** Nothing (can start immediately)
- **Blocks:** Auth, Catalog, Circulation work

### Hamza — Auth & JWT
- **Branch:** `feature/hamza-auth-m1`
- **Task:** 
  - JWT login endpoint
  - Token refresh endpoint
  - `/api/me` endpoint (current user)
- **Depends on:** Mohib's models

### Krish — Catalog APIs
- **Branch:** `feature/krish-catalog-m1`
- **Task:**
  - `/api/catalog/search?q=...`
  - `/api/catalog/books/{id}`
  - Read-only endpoints
- **Depends on:** Mohib's models

### Hanifa — Circulation Minimal
- **Branch:** `feature/hanifa-circulation-m1`
- **Task:**
  - `/api/loans/borrow`
  - `/api/loans/me`
  - Basic borrow/return flow
- **Depends on:** Mohib + Hamza

### Navin/Shrey
- **Status:** Paused (frontend work)
- **Unblock:** Once auth + catalog endpoints exist

---

## Communication

- **All feature branches MUST use PR workflow** (no direct commits to dev/main)
- **Each person owns their branch** - naming: `feature/{name}-{feature}`
- **Merge commits only** - preserves history for supervision
- **One feature per branch** - keep focused
- **Request reviews** before merging

**Good luck with Milestone 1! You have 25% locked in, now the team can build safely.** 🚀
