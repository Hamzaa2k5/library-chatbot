# Git Branching Strategy

This document outlines the branching strategy for the Dubai T1 Capstone project.

## Main Branches

### 1. `main`
- **Purpose**: Production-ready, stable version of the system
- **When to merge**: Only fully tested and approved sprint versions
- **Rules**:
  - ❌ No direct commits permitted
  - Always reflects the most stable build available
  - Official reference version of the project

### 2. `dev`
- **Purpose**: Integration branch for ongoing development
- **When to merge**: Completed and reviewed features/bugfixes
- **Rules**: 
  - All new features and non-urgent bug fixes must branch from here
  - Pull requests required for all merges
  - May be unstable during development

### 3. `version/sprint-x`
- **Purpose**: Official branch for each sprint (created from `dev` at sprint cutoff)
- **When to use**: Sprint-specific tracking and reporting
- **Rules**:
  - Created from `dev` at sprint freeze
  - Reports and deployment references link to this branch
  - Only features merged into `dev` before cutoff are included

## Individual Feature Branches

### Naming Convention
```
feature/<name>-<feature-description>
```

**Examples:**
- `feature/hamza-login`
- `feature/shrey-book-search`
- `feature/mohib-admin-dashboard`
- `feature/arham-borrowing-api`

### Rules
- ✅ Branch from `dev`, not `main`
- ✅ One feature/task per branch (keep focused)
- ✅ Owner: Single team member
- ✅ Branch name must include developer's name
- ❌ No direct work on `main`, `dev`, or `version/sprint-x`

## Workflow

### Creating a Feature Branch
```bash
# 1. Update dev locally
git checkout dev
git pull origin dev

# 2. Create feature branch
git checkout -b feature/<yourname>-<feature>

# 3. Make commits
git add .
git commit -m "Descriptive message"

# 4. Push to remote
git push -u origin feature/<yourname>-<feature>
```

### Submitting a Pull Request
1. Push your feature branch to remote
2. On Bitbucket, create a Pull Request: `feature/<yourname>-<feature>` → `dev`
3. Request review from team members
4. Address feedback and make updates
5. Once approved, merge using **merge commit** (not squash/rebase)

### Creating a Sprint Version
```bash
# At sprint cutoff, create version branch from dev
git checkout dev
git pull origin dev
git checkout -b version/sprint-1
git push -u origin version/sprint-1
```

Then create Pull Request: `version/sprint-1` → `main`

## Merge Strategy

- **Merge type**: Normal merges (merge commits) via Pull Requests
- **Why**: Preserves complete and traceable history of all contributions
- **Supports**: Supervision, assessment, and appeals if required

## Team Branches Status

- `main` ✅ Created
- `dev` ✅ Created
- Individual feature branches: To be created as features are assigned