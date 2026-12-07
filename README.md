# Dua Wall

A private family and friends circle where you make dua for each other during Ramadan, and the group says Ameen together.

## What it does

- **Circles:** create a circle for your family or close friends and invite people with a short code. Nothing is visible outside the circle.
- **Make dua:** post a dua in Arabic, English, or both. Pick a person to make it for, optionally add a photo, and tick "Far from home" for relatives abroad.
- **Ameen:** people tap Ameen on a dua. The post shows who said it, with no counts or rankings.
- **I made dua for you:** tap this on someone's post to let them know you are praying for them. They get a notification.
- **Dua of the day:** one dua each day, chosen for the time of day (sahoor, iftar, or any time). Sometimes it is a dua from your circle's posts from the last week.
- **Characters:** a hijabi and a boy character greet you, raise their hands during dua, and cheer when someone says Ameen. They are simple original illustrations, not licensed artwork.

## Run it

Requires Node.js 18 or newer. There are no npm dependencies.

```bash
npm start            # http://localhost:3000
npm test             # end-to-end smoke test
```

Set `PORT` and `DATA_FILE` to change the port or where data is stored. Data is kept in `data.json` (ignored by git).

## Project layout

```
server.js            HTTP server, JSON-file storage, API routes
seed-duas.json       Seed duas with sources (see verification note below)
public/index.html    App shell
public/styles.css    Styles
public/app.js        Client: views, characters, and handlers
test/smoke.js        End-to-end test of the family flow
```

## Verify before use

- **Seed duas:** the Arabic and transliteration were drafted by hand, and the English translations are our own paraphrases. Check each entry against a trusted source (Quran translation, hadith collection) before judges or family see it. The hadith entries in particular should have their references confirmed.
- **Photos:** photos are resized in the browser and stored inside the app's data. They are only visible to circle members.

## Not built yet (be honest about these)

- **Real sign-in.** Right now anyone can enter any email and sign in as that person. Before real family use, add a magic-link email or phone sign-in.
- **Real push notifications.** Notifications appear inside the app only. Prayer-time or iftar-time reminders need a scheduler and push delivery.
- **Production storage.** `data.json` is fine for a demo, but not for many users. Move to a real database before hosting for many families.
- **Privacy review.** Before inviting relatives, review what is stored, add a way to delete an account, and confirm who can see photos.
- **Full 3D characters.** The current characters are 2D illustrations with simple animation. Real 3D models can come later.

## Status

MVP built for the Ramadan Global Buildathon 2026. Next: verify seed duas, add real sign-in, and test with a few family members.
