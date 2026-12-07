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

- **Sign-in is a username and password.** No email, Google account, or outside service is needed. Passwords are stored as salted PBKDF2 hashes, never in plain text.
- **Five wrong tries lock sign-in for 15 minutes** for that username.
- **Circle owners can reset a member's password** from the circle page, since there is no email to send a reset link. The owner then tells the member the new password in person.
- **Simpler layout.** Streamlit's widgets are more limited than the Node version, so the interface is plainer. It's also less polished on phones.
- **Signing in is per browser session.** Refreshing the page or closing the tab asks you to sign in again.
- **Storage is a SQLite file** (`data.db`) in the app folder. On Streamlit Community Cloud, files can be lost when the app restarts or is redeployed. Don't rely on it for data you can't lose yet.

## Files

```
app.py           The Streamlit interface: sign-in, circles, duas, Ameen
db.py            Data layer: accounts and passwords, circles, posts, Ameen, notifications, daily dua
characters.py    The hijabi and boy characters, as SVG
seed_duas.json   Seed duas with sources (verify before use, see the main README)
tests/test_db.py Data-layer tests
requirements.txt Python packages
```

If you ran an earlier version that used Google sign-in, delete the old `data.db` file. Its accounts don't have passwords.

## Run it locally

Requires Python 3.10 or newer.

```bash
cd streamlit-app
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://localhost:8501, choose **Create account**, and share the app with family. No setup file is needed.

To run the tests:

```bash
python -m unittest discover -s tests -v
```

## Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub.
2. Choose **Create app → Deploy a public app from GitHub**, or a private app if your account allows it.
3. Set the repository to `itsAsmaa/dua-wall`, the branch to `main`, and the **main file path** to `streamlit-app/app.py`.
4. Deploy. The first build takes a few minutes.

If the build can't find `requirements.txt`, copy `streamlit-app/requirements.txt` to the repository root and deploy again.

## Before real family use

1. **Verify the seed duas** against a trusted source. The Arabic is drafted, and the translations are paraphrases. Confirm the hadith references.
2. **Test with two accounts** before inviting family, including posting, Ameen, a password reset, and deleting an account.
3. **Move storage to a database that persists**, such as a hosted Postgres, before relying on the data.
4. **Agree on passwords with family.** Anyone who knows a username can try to sign in, so each person should use a password only they know. Owners should reset passwords only for people they know.
