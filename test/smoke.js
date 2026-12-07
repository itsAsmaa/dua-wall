'use strict';

// End-to-end test of the family flow, using a temporary database.
// Run with: npm test
process.env.DEV_SHOW_LINKS = '1';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { start } = require('../server');

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dua-wall-'));
const dbFile = path.join(dir, 'test.db');

async function main() {
  const server = await start({ port: 0, file: dbFile });
  const base = `http://localhost:${server.address().port}`;

  async function api(method, p, token, body) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    const res = await fetch(base + p, { method, headers, body: body ? JSON.stringify(body) : undefined });
    const data = await res.json().catch(() => ({}));
    return { status: res.status, data };
  }

  // Sign in through the emailed-link flow (dev mode returns the link).
  async function signIn(name, email) {
    const req = await api('POST', '/api/auth/request', null, { name, email });
    assert.equal(req.status, 200);
    const token = req.data.devLink.split('#verify=')[1];
    const verified = await api('POST', '/api/auth/verify', null, { token });
    assert.equal(verified.status, 200, JSON.stringify(verified.data));
    return { token: verified.data.token, user: verified.data.user };
  }

  try {
    // Health and static files
    assert.equal((await api('GET', '/api/health')).status, 200);
    const home = await fetch(base + '/');
    assert.equal(home.status, 200);
    assert.match(await home.text(), /Dua Wall/);
    assert.equal((await fetch(base + '/../package.json')).status, 404, 'no path traversal');

    // Auth is required for app data
    assert.equal((await api('GET', '/api/circles')).status, 401);

    // Magic link: works once, then cannot be reused
    const linkReq = await api('POST', '/api/auth/request', null, { name: 'Test', email: 'once@example.com' });
    const linkToken = linkReq.data.devLink.split('#verify=')[1];
    assert.equal((await api('POST', '/api/auth/verify', null, { token: linkToken })).status, 200);
    assert.equal((await api('POST', '/api/auth/verify', null, { token: linkToken })).status, 400, 'link is single-use');
    assert.equal((await api('POST', '/api/auth/verify', null, { token: 'deadbeef' })).status, 400, 'unknown link rejected');

    // Rate limit on link requests
    for (let i = 0; i < 5; i++) await api('POST', '/api/auth/request', null, { name: 'Spam', email: 'spam@example.com' });
    assert.equal((await api('POST', '/api/auth/request', null, { name: 'Spam', email: 'spam@example.com' })).status, 429);

    // Sign in family members
    const owner = await signIn('Layla', 'layla@example.com');
    const sister = await signIn('Yusuf', 'yusuf@example.com');
    const outsider = await signIn('Omar', 'omar@example.com');

    // Create a circle and join with its code
    const created = await api('POST', '/api/circles', owner.token, { name: 'Family' });
    assert.equal(created.status, 201);
    const circleId = created.data.circle.id;
    const joined = await api('POST', '/api/circles/join', sister.token, { code: created.data.circle.code });
    assert.equal(joined.data.circle.members.length, 2);

    // Outsider cannot read the circle
    assert.equal((await api('GET', `/api/circles/${circleId}/posts`, outsider.token)).status, 403);

    // Post a dua for Yusuf, Yusuf says Ameen, and Layla makes dua back
    const sisterId = joined.data.circle.members.find((m) => m.name === 'Yusuf').id;
    const forPost = await api('POST', `/api/circles/${circleId}/posts`, owner.token, {
      text: "Ameen for Yusuf's exams. Rabbi zidni 'ilma.",
      forUserId: sisterId,
      farFromHome: true,
    });
    assert.equal(forPost.status, 201);
    const postId = forPost.data.post.id;

    const ameen = await api('POST', `/api/posts/${postId}/ameen`, sister.token);
    assert.deepEqual(ameen.data.post.ameenNames, ['Yusuf']);
    assert.deepEqual((await api('POST', `/api/posts/${postId}/ameen`, sister.token)).data.post.ameenNames, []);
    await api('POST', `/api/posts/${postId}/ameen`, sister.token);

    const madeFor = await api('POST', `/api/posts/${postId}/made-for`, sister.token);
    assert.equal(madeFor.data.sentTo, 'Layla');
    assert.equal((await api('POST', `/api/posts/${postId}/made-for`, owner.token)).status, 400, "can't make dua for own post");

    // Notifications
    const yusufNotes = await api('GET', '/api/notifications', sister.token);
    assert.ok(yusufNotes.data.items.some((n) => n.type === 'posted_for'));
    const laylaNotes = await api('GET', '/api/notifications', owner.token);
    assert.ok(laylaNotes.data.items.some((n) => n.type === 'made_for'));
    assert.equal(laylaNotes.data.unread, 1);
    await api('POST', '/api/notifications/read', owner.token);
    assert.equal((await api('GET', '/api/notifications', owner.token)).data.unread, 0);

    // Photos must be images
    const badPhoto = await api('POST', `/api/circles/${circleId}/posts`, owner.token, {
      text: 'x', photo: 'data:text/html;base64,PGh0bWw+',
    });
    assert.equal(badPhoto.status, 400);

    // Daily dua always returns something usable
    const daily = await api('GET', `/api/circles/${circleId}/daily`, owner.token);
    assert.ok(['seed', 'circle'].includes(daily.data.dua.source));

    // Only the author or owner can delete a post
    assert.equal((await api('DELETE', `/api/posts/${postId}`, sister.token)).status, 403, 'non-author cannot delete');
    assert.equal((await api('DELETE', `/api/posts/${postId}`, owner.token)).status, 200, 'author can delete own post');

    // Members can't remove others unless they own the circle
    const removeAttempt = await api('POST', `/api/circles/${circleId}/remove`, sister.token, { userId: owner.user.id });
    assert.equal(removeAttempt.status, 403);
    const removed = await api('POST', `/api/circles/${circleId}/remove`, owner.token, { userId: sisterId });
    assert.equal(removed.data.circle.members.length, 1);

    // Logout ends the session
    await api('POST', '/api/auth/logout', outsider.token);
    assert.equal((await api('GET', '/api/me', outsider.token)).status, 401);

    // Deleting an account hands ownership of shared circles to another member
    const handoff = await api('POST', '/api/circles/join', sister.token, { code: created.data.circle.code });
    assert.equal(handoff.status, 200);
    assert.equal((await api('DELETE', '/api/me', owner.token)).status, 200);
    assert.equal((await api('GET', '/api/me', owner.token)).status, 401);
    const after = await api('GET', `/api/circles/${circleId}`, sister.token);
    assert.equal(after.data.circle.ownerId, sister.user.id, 'ownership passed to remaining member');

    console.log('Smoke test passed');
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
