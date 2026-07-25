# Phase 1 Setup — Plugging into Instagram

Follow these steps in order. Steps A–C are manual (only you can do them).
After that, everything is commands.

---

## Step A — Switch Instagram to a Professional (Creator) account  [2 min]

1. Open the Instagram app → your profile → menu (☰) → **Settings and activity**
2. Scroll to **Account type and tools** → **Switch to professional account**
3. Choose **Creator**, pick any category, skip the optional prompts.

Free, reversible, changes nothing visible on your profile. Without this,
Instagram's API cannot see your account.

---

## Step B — Create the Meta developer app  [the "boss fight", ~30–60 min]

This "app" is just a credential container. Nobody but you will ever use it,
and it never needs Meta's review because it only touches your own account.

1. Go to **https://developers.facebook.com** → log in with the Facebook
   account (create one if needed — it doesn't need any content on it).
2. Top-right → **My Apps** → **Create App**.
3. When asked for a use case, pick the one that mentions
   **Instagram** (wording changes often; anything like "Access the Instagram
   API" / "Instagram API setup with Instagram login" is correct).
   If asked for app type, choose **Business**.
4. Name it anything (e.g. `reel-machine`). Create the app.
5. In the left sidebar of your new app's dashboard, find
   **Instagram → API setup with Instagram business login**.
6. Under **"1. Add an Instagram account"** (or "Generate access tokens"):
   click **Add account** and log in with YOUR Instagram account
   (the Creator account from Step A).
7. Once added, click **Generate token** next to your account.
   - It will show a permissions/scopes screen — approve everything it asks
     (`instagram_business_basic`, `instagram_business_manage_insights`,
     `instagram_business_content_publish`).
   - Copy the token it gives you. It is a LONG string. This is a
     **long-lived token (60 days)** — our code will keep it renewed forever.
8. Also copy from the same page (or App settings → Basic):
   - **Instagram App ID**
   - **Instagram App Secret**

> Stuck at any screen? Meta moves these menus around constantly.
> Take a screenshot and show me — I'll navigate from what you see.

---

## Step C — Create the .env file  [2 min]

In this folder:

```
cp .env.example .env
```

Open `.env` in any editor and paste your three values:

```
INSTAGRAM_APP_ID=...
INSTAGRAM_APP_SECRET=...
INSTAGRAM_ACCESS_TOKEN=...   <- the long token from Step B.7
```

`.env` is in `.gitignore` — it never leaves your machine.

---

## Step D — Install and verify  [5 min]

```
cd ~/Desktop/insta-automation
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python check_setup.py
```

`check_setup.py` should print your Instagram username and follower count.
If it does — the boss fight is won, the token works, and it will now
auto-renew itself forever.

---

## Step E — Pull your first real data  [1 min]

```
python collect_metrics.py
```

This fetches every reel on your account and its performance numbers
(views, reach, average watch time, likes, saves, shares) into
`data/reels.db`, then prints a leaderboard of your reels by retention signal.

Run it any time — each run adds a fresh snapshot, building the history
the learning system will use.

---

## Free keys we'll need in LATER phases (skip for now)

| Phase | Key | Where |
|---|---|---|
| 2–3 | Gemini API key | https://aistudio.google.com → Get API key |
| 4 | ElevenLabs API key | https://elevenlabs.io → Profile → API key |
| 4 | Pexels API key | https://www.pexels.com/api/ |
| 4 | Pixabay API key | https://pixabay.com/api/docs/ |
| 5 | Supabase project | https://supabase.com (no card needed) |
