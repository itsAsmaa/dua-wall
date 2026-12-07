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

- **Sign-in is an email and a PIN** (4 to 8 digits), not a passkey. Streamlit doesn't support passkeys. PINs are stored as salted PBKDF2 hashes, and five wrong PINs lock an account for 15 minutes. A PIN is weaker than a passkey, so pick one only you know.
- **New accounts verify their email.** A 6-digit code is emailed through [Brevo](https://www.brevo.com). The account is created only after the correct code is entered. Codes expire after 10 minutes and lock after 5 wrong guesses. Existing accounts sign in with the PIN.
- **Simpler layout.** Streamlit's widgets are more limited than the Node version, so the interface is plainer. It's also less polished on phones.
- **Storage is a SQLite file** (`data.db`) in the app folder. On Streamlit Community Cloud, files can be lost when the app restarts or is redeployed. Don't rely on it for data you can't lose yet.

## Files

```
app.py           The Streamlit interface
db.py            Data layer: users, PINs, email codes, circles, posts, Ameen, notifications, daily dua
mail.py          Sends sign-up codes through Brevo
characters.py    The hijabi and boy characters, as SVG
seed_duas.json   Seed duas with sources (verify before use, see the main README)
tests/test_db.py Data-layer tests
requirements.txt Python packages
```

## Run it locally

Requires Python 3.10 or newer.

```bash
cd streamlit-app
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the address Streamlit prints (usually http://localhost:8501).

To run the tests:

```bash
python -m unittest discover -s tests -v
```

## Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub.
2. Choose **Create app → Deploy a public app from GitHub**, or a private app if your Streamlit account allows it.
3. Set the repository to `itsAsmaa/dua-wall`, the branch to `main`, and the **main file path** to `streamlit-app/app.py`.
4. Deploy. The first build takes a few minutes.

If the build can't find `requirements.txt`, copy `streamlit-app/requirements.txt` to the repository root and deploy again.

## Email setup (Brevo)

1. Create a free account at https://www.brevo.com. No credit card is needed for the free plan (300 emails a day).
2. In Brevo, go to **Senders & IPs → Senders** and add a sender address you can receive email at. Click the verification link Brevo emails you. Brevo only sends from verified senders.
3. Create an API key under **SMTP & API → API keys**.
4. In Streamlit Community Cloud, open the app's **Settings → Secrets** and add:
   ```toml
   BREVO_API_KEY = "your key"
   BREVO_SENDER_EMAIL = "the verified sender address"
   BREVO_SENDER_NAME = "Dua Wall"
   ```
   Never put the key in the code or in git.

For local testing without email, set `DUA_DEV_SHOW_CODES=1`. The code then appears on the sign-up screen. Never set this in the deployed app.

## Before real family use

1. **Verify the seed duas** against a trusted source. The Arabic is drafted, and the translations are paraphrases. Confirm the hadith references.
2. **Confirm your Brevo setup works** by signing up with your own email and receiving the code.
3. **Move storage to a database that persists**, such as a hosted Postgres or a Streamlit-supported storage option, before relying on the data.
4. **Review privacy.** Photos are stored in the database and shown only to circle members.
