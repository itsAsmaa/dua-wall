# Dua Wall (Streamlit version)

The same family and friends app, rebuilt in Python with Streamlit so it can be hosted on Streamlit Community Cloud.

## What's the same

- Circles with invite codes
- Posting a dua for the whole circle or one person, with an optional photo and a "Far from home" tag
- Ameen, with the names of people who said it
- "I made dua for you" notifications
- Dua of the day, chosen for sahoor, iftar, or any time, sometimes from the circle's posts
- The same original hijabi and boy characters, drawn in SVG
- Account deletion, with circles handed to another member

## What's different

- **Sign-in is with Google.** Members click "Log in with Google." Google confirms the email address, so no PIN, password, or email code is needed. Anyone without a Google account can't sign in.
- **No email service is needed.** There's no API key for sending email.
- **Simpler layout.** Streamlit's widgets are more limited than the Node version, so the interface is plainer. It's also less polished on phones.
- **Storage is a SQLite file** (`data.db`) in the app folder. On Streamlit Community Cloud, files can be lost when the app restarts or is redeployed. Don't rely on it for data you can't lose yet.

## Files

```
app.py           The Streamlit interface, including Google sign-in
db.py            Data layer: users, circles, posts, Ameen, notifications, daily dua
characters.py    The hijabi and boy characters, as SVG
seed_duas.json   Seed duas with sources (verify before use, see the main README)
tests/test_db.py Data-layer tests
requirements.txt Python packages
```

## Google sign-in setup

You create a Google OAuth client once. It gives you a client ID and secret, which Streamlit uses to run the sign-in. These are sign-in settings, not an email key.

1. In the [Google Cloud console](https://console.cloud.google.com), create a project. Google may ask you to accept its terms, and may ask for billing details. Check that before you start.
2. Under **Google Auth Platform**, set up the consent screen. Add the app name and your email as the developer contact.
3. Create a **Web application** OAuth client. Add the redirect URI for where the app runs:
   - Local: `http://localhost:8501/oauth2callback`
   - Streamlit Cloud: `https://<your-app-address>/oauth2callback`
4. Copy the Client ID and Client secret.
5. While the app is in **Testing**, add each family member's Google email under **Audience → Test users**. Google allows up to 100 test users. To let anyone sign in, switch the app to **In production**.

## Run it locally

Requires Python 3.10 or newer.

```bash
cd streamlit-app
python -m pip install -r requirements.txt
```

Create `streamlit-app/.streamlit/secrets.toml`. This file is ignored by git.

```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "a long random string you make up"
client_id = "your client id"
client_secret = "your client secret"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

Then start the app:

```bash
python -m streamlit run app.py
```

Open http://localhost:8501 and click **Log in with Google**.

To run the tests:

```bash
python -m unittest discover -s tests -v
```

## Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub.
2. Choose **Create app → Deploy a public app from GitHub**, or a private app if your account allows it.
3. Set the repository to `itsAsmaa/dua-wall`, the branch to `main`, and the **main file path** to `streamlit-app/app.py`.
4. Before deploying, open the app's **Settings → Secrets** and paste the `[auth]` block from above. Set `redirect_uri` to your deployed address, `https://<your-app-address>/oauth2callback`.
5. Add that same `/oauth2callback` address to the redirect URIs in your Google OAuth client.
6. Deploy. The first build takes a few minutes.

If the build can't find `requirements.txt`, copy `streamlit-app/requirements.txt` to the repository root and deploy again.

## Before real family use

1. **Verify the seed duas** against a trusted source. The Arabic is drafted, and the translations are paraphrases. Confirm the hadith references.
2. **Test with two Google accounts** before inviting family, including posting, Ameen, and deleting an account.
3. **Move storage to a database that persists**, such as a hosted Postgres, before relying on the data.
4. **Review privacy.** Photos are stored in the database and shown only to circle members. The app asks Google only for name and email.
