# Connecting the data to Supabase (cloud Postgres)

Your reels/metrics move from the local `reels.db` file to a Supabase database
in the cloud — so a scheduler (Phase 6) can reach it even with your laptop off,
and you get a web dashboard to browse the data.

You do steps 1–3 (I can't sign up for you). Then I test + create the tables +
repopulate your 28 reels from here.

---

## Step 1 — Create a Supabase project  [~3 min]

1. Go to **https://supabase.com** → **Start your project** → sign in
   (the "Continue with GitHub" option is the fastest).
2. **New project**:
   - **Name:** `reel-machine`
   - **Database Password:** click *Generate a password* and **SAVE IT** somewhere
     (you'll need it in step 2). If you set your own, avoid `@ : / ?` characters —
     they confuse connection strings.
   - **Region:** pick the closest — **Mumbai** or **Singapore**.
   - Create. Provisioning takes ~2 minutes (watch for "Project is ready").

---

## Step 2 — Copy the connection string  [~1 min]

1. In your project, click **Connect** (top of the page).
2. Choose the **Connection string** tab.
3. Select the **Session pooler** option (NOT "Direct connection" — the pooler
   works from home internet; direct connection often doesn't).
4. Copy the URI. It looks like:

   ```
   postgresql://postgres.abcdefgh:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
   ```

5. Replace `[YOUR-PASSWORD]` with the database password from step 1.

---

## Step 3 — Put it in .env  [~1 min]

Open `.env` and paste the finished string:

```
SUPABASE_DB_URL=postgresql://postgres.abcdefgh:yourpassword@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
```

Save the file, then tell me "done" — I'll verify the connection, create the
tables, and pull your reels into Supabase.

---

## Step 4 — (I run this) verify + populate

```
python check_db.py          # confirms the connection works, creates tables
python collect_metrics.py   # re-pulls your 28 reels into the cloud database
```

Then, in Supabase → **Table Editor**, you'll see your `reels` and `metrics`
tables filled with data, browsable like a spreadsheet.
