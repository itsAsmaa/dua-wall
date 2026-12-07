'use strict';

// End-to-end smoke test: starts the server on a temporary data file and walks
// through the main family flow. Run with: npm test
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { start } = require('../server');

const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'dua-wall-')), 'data.json');

async function main() {
  const server = await start({ port: 0, file: tmp });
  const base = `http://localhost:${server.address().port}`;

  async function api(method, p, token, body) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    const res = await fetch(base + p, { method, headers, body: body ? JSON.stringify(body) : undefined });
    const data = await res.json().catch(() => ({}));
    return { status: res.status, data };
  }

  try {
    // Health and static files
    assert.equal((await api('GET', '/api/health')).status, 200);
    const home = await fetch(base + '/');
    assert.equal(home.status, 200);
    assert.match(await home.text(), /Dua Wall/);
    assert.equal((await fetch(base + '/../package.json')).status, 404, 'no path traversal');

    // Sign in two family members
    const owner = (await api('POST', '/api/login', null, { name: 'Layla', email: 'layla@example.com' })).data;
    const sister = (await api('POST', '/api/login', null, { name: 'Yusuf', email: 'yusuf@example.com' })).data;
    assert.ok(owner.token && sister.token);

    // Auth is required
    assert.equal((await api('GET', '/api/circles')).status, 401);

    // Create a circle and join with its code
    const created = await api('POST', '/api/circles', owner.token, { name: 'Family' });
    assert.equal(created.status, 201);
    const circleId = created.data.circle.id;
    const code = created.data.circle.code;
    const joined = await api('POST', '/api/circles/join', sister.token, { code });
    assert.equal(joined.data.circle.members.length, 2);

    // Outsider cannot read the circle
    const outsider = (await api('POST', '/api/login', null, { name: 'Omar', email: 'omar@example.com' })).data;
    assert.equal((await api('GET', `/api/circles/${circleId}/posts`, outsider.token)).status, 403);

    // Post a dua for Yusuf, then Yusuf says Ameen and makes dua back
    const sisterId = joined.data.circle.members.find((m) => m.name === 'Yusuf').id;
    const forPost = await api('POST', `/api/circles/${circleId}/posts`, owner.token, {
      text: 'Ameen for Yusuf\'s exams. Rabbi zidni ilma.',
      forUserId: sisterId,
      farFromHome: true,
    });
    assert.equal(forPost.status, 201);
    const postId = forPost.data.post.id;

    const ameen = await api('POST', `/api/posts/${postId}/ameen`, sister.token);
    assert.deepEqual(ameen.data.post.ameenNames, ['Yusuf']);
    const unAmeen = await api('POST', `/api/posts/${postId}/ameen`, sister.token);
    assert.deepEqual(unAmeen.data.post.ameenNames, []);
    await api('POST', `/api/posts/${postId}/ameen`, sister.token);

    const madeFor = await api('POST', `/api/posts/${postId}/made-for`, sister.token);
    assert.equal(madeFor.status, 200);
    assert.equal(madeFor.data.sentTo, 'Layla');

    // Yusuf gets the "posted for you" notification; Layla gets "made dua for you"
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
    assert.ok(daily.data.dua.source === 'seed' || daily.data.dua.source === 'circle');

    // Only the author or owner can delete; members can't be removed by non-owners
    assert.equal((await api('DELETE', `/api/posts/${postId}`, sister.token)).status, 403, 'non-author cannot delete');
    assert.equal((await api('DELETE', `/api/posts/${postId}`, owner.token)).status, 200, 'author can delete own post');
    const sisterFresh = await api('POST', '/api/login', null, { name: 'Yusuf', email: 'yusuf@example.com' });
    const removeAttempt = await api('POST', `/api/circles/${circleId}/remove`, sisterFresh.data.token, { userId: owner.user.id });
    assert.equal(removeAttempt.status, 403);

    // Owner can remove a member
    const removed = await api('POST', `/api/circles/${circleId}/remove`, owner.token, { userId: sisterId });
    assert.equal(removed.data.circle.members.length, 1);

    console.log('Smoke test passed');
  } finally {
    server.close();
    fs.rmSync(path.dirname(tmp), { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
