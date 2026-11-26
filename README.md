# GEO-TECH Systems app

## Run locally

By default, the app uses CSV files in `data/`. The existing local data stays
on this computer; it is excluded from Git and will not be imported by the
Streamlit deployment steps below.

```powershell
.\venv\Scripts\python.exe -m streamlit run app.py
```

PINs are hashed in both local and PostgreSQL storage. Keep
`.streamlit/secrets.toml` private and out of Git. The company email and SMS
features also require their respective `[email]` and `[sms]` settings in
Streamlit secrets.

## Deploy with Streamlit Community Cloud and PostgreSQL

This deployment uses a **new, empty PostgreSQL database** so the hosted app
starts with new profiles. The existing files in `data/`, including
`users.csv`, are not copied, modified, or uploaded. PostgreSQL is used for
persistent hosted application data; the deployed app's local filesystem is
not persistent storage.

### 1. Create a PostgreSQL database

Supabase is one managed PostgreSQL option and is supported by the included
schema; another PostgreSQL provider can be used if it supports the same
schema and connection URI.

1. Create a **new, empty database/project**. Do not select or connect a
   database containing records you want to keep separate.
2. Open its SQL editor and run [`supabase/schema.sql`](./supabase/schema.sql).
   This creates the tables, constraints, indexes, and sequences the app needs.
   The script is repeatable and does not import or delete application records.
3. Copy the provider's PostgreSQL connection URI. Keep the URI private and
   use a database account with permission to read and write the app tables.

### 2. Push the app source to GitHub

Create a private GitHub repository for this project. In PowerShell, from the
project folder, initialize Git and stage the source:

```powershell
git init
git add .
git status --short
```

Review the staged files before committing. The existing [`.gitignore`](./.gitignore)
excludes `data/`, the local virtual environment, and
`.streamlit/secrets.toml`; do not force-add local data or secrets. Then commit
and push to the private repository:

```powershell
git commit -m "Prepare app for Streamlit deployment"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_PRIVATE_REPO.git
git push -u origin main
```

### 3. Deploy `app.py`

In Streamlit Community Cloud, create an app from the GitHub repository,
select the branch you pushed, and set the main file to `app.py`.

In the app's **Settings → Secrets**, add the following TOML values, replacing
the placeholders with your own private database URI and a new 8-digit admin
PIN:

```toml
STORAGE_BACKEND = "postgres"
DATABASE_URL = "postgresql://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require"
INITIAL_ADMIN_PIN = "REPLACE_WITH_A_PRIVATE_8_DIGIT_PIN"
```

Keep these three values at the TOML top level, before any `[email]` or `[sms]`
section. Values placed after a section header become part of that section and
are not read as global database settings.

Add your `[email]` and `[sms]` settings there too if those services should be
available. Do not upload `.streamlit/secrets.toml` or commit credentials to
GitHub.

### 4. Create staff profiles

On the first start, the app checks that the required PostgreSQL tables exist.
If the database has no users, it creates only the initial administrator
account (`admin`) using `INITIAL_ADMIN_PIN`; the PIN is stored as a hash.
This bootstrap does not read or import local CSV files. Sign in with that
account and use the Admin page to create the new staff profiles. After the
first successful login, remove `INITIAL_ADMIN_PIN` from Streamlit Cloud
secrets; existing user accounts will continue to work.

If startup reports a missing table, verify that `supabase/schema.sql` was run
against the same database used by `DATABASE_URL`. If connection fails, check
the URI, database permissions, and provider network settings. The app does
not silently fall back to local CSV storage when PostgreSQL is selected.

## App information

- The `National Service / Intern` role can sign in/out, view its own
  attendance, and use **My Account**. It can view operational information in
  read-only mode but cannot access Admin or modify records.
- Admins, Receptionists, and Managers can use **Send Email** when the company
  Gmail account is configured.
- PIN change and recovery codes are sent to the verified phone number. SMS
  delivery requires the Wigal FROG settings under `[sms]`.
- Departments categorize staff but do not grant page access; permissions are
  controlled by each staff member's role.
- Static logo and carousel assets in `assets/` are included with the app.
  Estimate logos uploaded in PostgreSQL mode are stored in the `app_assets`
  table; local-mode uploads remain in `assets/`.

GitHub stores the source code; Streamlit Community Cloud hosts the app, and
PostgreSQL stores its persistent operational data.
