# Sign-in (email link and Google)

Signing in is optional. It's only needed for the bucket list and follows.
ShotSpot uses Supabase Auth, so it never sees or stores a password:

- **Email link:** visitors type their email and get a one-time sign-in link.
- **Google:** "Continue with Google".

Both come back to `/auth/callback`, which exchanges a one-time code for a
session in secure, http-only cookies and then continues only to a page on
ShotSpot (no open redirects). Each person can only read or change their own
saves and follows (Row Level Security, tested in
`tests/test_db_functions.py`).

## One-time setup

### 1. Supabase: where sign-in links may go back to

Supabase dashboard → your project → **Authentication → URL Configuration**:

- **Site URL:** `https://shotspot-by-aj.vercel.app`
- **Redirect URLs** (add each):
  - `https://shotspot-by-aj.vercel.app/auth/callback`
  - `https://shotspot-*-anushka-joshis-projects.vercel.app/auth/callback` (preview sites)
  - `http://localhost:3000/auth/callback` (your computer)

Email links work as soon as this is saved: **Authentication → Providers →
Email** is on by default. Supabase's built-in email sender only sends a few
emails an hour, which is fine for testing; before a public launch, connect
your own sender under **Authentication → Emails → SMTP Settings** (for
example Resend's free plan).

### 2. Google (optional)

1. Google Cloud console (project `shotspot-516120`) → **APIs & Services →
   OAuth consent screen**: choose *External*, app name **ShotSpot**, your
   support email, and add `supabase.co` and `vercel.app` as authorised
   domains. Only the basic scopes (email, profile, openid) are needed.
2. **APIs & Services → Credentials → Create credentials → OAuth client ID →
   Web application.** Under *Authorised redirect URIs* add:
   `https://vwybfnuhetafxkmxxqzo.supabase.co/auth/v1/callback`
3. Copy the **Client ID** and **Client secret** into Supabase →
   **Authentication → Providers → Google** → enable → paste → save. The
   secret goes only into Supabase, never into this repository or Vercel.
4. Vercel → Settings → Environment Variables: add `NEXT_PUBLIC_AUTH_GOOGLE`
   = `on`, then redeploy. Until then, the Google button stays hidden.

## What's stored

Supabase keeps the account (email address, and for Google the name it
provides). ShotSpot's own tables keep only the person's saves and follows.
"Remove my saves and follows" on My ShotSpot deletes those rows; to delete
the account itself, remove the user in Supabase → Authentication → Users.
