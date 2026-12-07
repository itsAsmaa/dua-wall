# Dua Wall

A private family and friends circle where you make dua for each other during Ramadan, and the group says Ameen together.

## What it does

- **Sign in by email link:** enter your name and email, and get a one-time sign-in link valid for 15 minutes. No password. Requests are rate-limited.
- **Circles:** create a circle for your family or close friends and invite people with a short code. Only members can see a circle's posts.
- **Make dua:** post in Arabic, English, or both. Pick someone to make it for, optionally add a photo, and tick "Far from home" for relatives abroad.
- **Ameen:** members tap Ameen on a dua. The post lists who said it, with no counts or rankings.
- **I made dua for you:** tap this on someone's post to let them know you are praying for them. They get a notification.
- **Dua of the day:** one dua each day, chosen for the time of day (sahoor, iftar, or any time). Sometimes it's a dua from your circle's posts from the last week.
- **Delete your account:** removes your posts, memberships, and notifications. Circles you own pass to another member, or are deleted if you were alone.
- **Characters:** a hijabi and a boy character greet you, raise their hands during dua, and cheer on Ameen. They are simple original 2D illustrations, not licensed artwork.

## Run it

Requires Node.js 22.13 or newer. There are no npm dependencies. Data is stored in SQLite (`data.db`, ignored by git).

```bash
npm start     # http://localhost:3000
npm test      # end-to-end test of the family flow
```

Environment variables:

| Variable | Purpose |
| --- | --- |
| `PORT` | Port to listen on (default 3000) |
| `DATA_FILE` | Path to the SQLite database (default `data.db`) |
| `PUBLIC_URL` | Public address used in sign-in links, for example `https://duawall.example.com` |
| `DEV_SHOW_LINKS` | Set to `1` to return the sign-in link in the API response. Local testing only. Never set this in production. |

## Project layout

```
server.js            HTTP server, SQLite storage, auth, and API routes
seed-duas.json       Seed duas with sources (see verification note below)
public/index.html    App shell
public/styles.css    Styles
public/app.js        Client: sign-in, views, characters, and handlers
test/smoke.js        End-to-end test of the family flow
```

## Before real family use

1. **Connect email delivery.** Sign-in links are currently only printed to the server log, so no one gets an email yet. Replace `sendLoginEmail` in `server.js` with your email provider (for example Resend, Postmark, or SMTP) and set `PUBLIC_URL`.
2. **Verify the seed duas.** The Arabic and transliterations were drafted by hand, and the English translations are paraphrases. Check each entry against a trusted source (a Quran translation, a hadith collection). Confirm the hadith references especially.
3. **Host it on HTTPS** with a persistent disk for the database, or move to a hosted database if many families will use it.
4. **Review privacy.** Photos are stored in the database and visible only to circle members. Read the data handling and deletion behavior before inviting relatives.

## Not built yet

- **Push or scheduled reminders.** Notifications appear only inside the app. Prayer-time or iftar-time reminders need a scheduler and push delivery.
- **Email and phone accounts beyond the link.** Only email sign-in is built.
- **Full 3D characters.** The current characters are 2D illustrations with simple animation.
- **Admin tools.** There is no way to moderate posts beyond removing your own, or to see abuse reports.

## Status

Full MVP for the Ramadan Global Buildathon 2026: sign-in, circles, posts, Ameen, daily dua, notifications, and account deletion. Email delivery and seed-dua verification are the blockers before real use.

## Deploy to Render

The repo includes `render.yaml`, a Render blueprint.

1. In Render, choose **New → Blueprint** and connect `itsAsmaa/dua-wall`.
2. When asked for `PUBLIC_URL`, enter the address Render gives the service, for example `https://dua-wall.onrender.com`.
3. Deploy. The database is stored on a 1 GB persistent disk at `/var/data`.
4. Check that `https://<your-address>/api/health` returns `{"ok":true}`.

Notes:
- The persistent disk needs Render's **Starter** plan (paid). The free plan's storage is erased on each restart.
- Do not set `DEV_SHOW_LINKS` on Render.
- Passkeys are tied to the domain in `PUBLIC_URL`. Set it once and keep it the same.
