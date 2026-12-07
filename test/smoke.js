'use strict';

// End-to-end test of the family flow, using a temporary database.
// It uses a software passkey (a real P-256 key pair) to produce WebAuthn
// responses, so the server's passkey checks run for real.
// Run with: npm test
process.env.PUBLIC_URL = 'http://localhost:3000';

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { start } = require('../server');

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dua-wall-'));
const dbFile = path.join(dir, 'test.db');
const ORIGIN = process.env.PUBLIC_URL;

// ---------- Software authenticator ----------

const b64u = (buf) => Buffer.from(buf).toString('base64url');
const fromB64u = (s) => Buffer.from(s, 'base64url');

// Minimal CBOR encoders for the few shapes WebAuthn needs.
function cborHead(major, n) {
  if (n < 24) return Buffer.from([(major << 5) | n]);
  if (n < 256) return Buffer.from([(major << 5) | 24, n]);
  return Buffer.from([(major << 5) | 25, n >> 8, n & 0xff]);
}
const cborText = (s) => Buffer.concat([cborHead(3, s.length), Buffer.from(s)]);
const cborBytes = (b) => Buffer.concat([cborHead(2, b.length), b]);
const cborInt = (n) => (n >= 0 ? cborHead(0, n) : cborHead(1, -1 - n));

function makeAuthenticator() {
  const { privateKey, publicKey } = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
  const jwk = publicKey.export({ format: 'jwk' });
  const x = fromB64u(jwk.x);
  const y = fromB64u(jwk.y);
  const credId = crypto.randomBytes(32);
  // COSE_Key map: kty=2 (EC2), alg=-7 (ES256), crv=1 (P-256), x, y
  const coseKey = Buffer.concat([
    cborHead(5, 5),
    cborInt(1), cborInt(2),
    cborInt(3), cborInt(-7),
    cborInt(-1), cborInt(1),
    cborInt(-2), cborBytes(x),
    cborInt(-3), cborBytes(y),
  ]);
  return { privateKey, credId, coseKey };
}

function clientData(type, challenge) {
  return Buffer.from(JSON.stringify({ type, challenge, origin: ORIGIN, crossOrigin: false }));
}

function createCredential(auth, options) {
  const rpIdHash = crypto.createHash('sha256').update('localhost').digest();
  // flags: UP (0x01) | UV (0x04) | AT (0x40), attested credential data included
  const authData = Buffer.concat([
    rpIdHash,
    Buffer.from([0x45]),
    Buffer.alloc(4),
    Buffer.alloc(16),
    Buffer.from([0, auth.credId.length]),
    auth.credId,
    auth.coseKey,
  ]);
  // attestationObject: { fmt: "none", attStmt: {}, authData }
  const attestationObject = Buffer.concat([
    cborHead(5, 3),
    cborText('fmt'), cborText('none'),
    cborText('attStmt'), cborHead(5, 0),
    cborText('authData'), cborBytes(authData),
  ]);
  return {
    id: b64u(auth.credId),
    rawId: b64u(auth.credId),
    type: 'public-key',
    clientExtensionResults: {},
    response: {
      clientDataJSON: b64u(clientData('webauthn.create', options.challenge)),
      attestationObject: b64u(attestationObject),
    },
  };
}

function getAssertion(auth, options, counter = 1) {
  const rpIdHash = crypto.createHash('sha256').update('localhost').digest();
  const authData = Buffer.concat([rpIdHash, Buffer.from([0x05]), Buffer.from([0, 0, 0, counter])]);
  const cdata = clientData('webauthn.get', options.challenge);
  const signature = crypto.sign('sha256', Buffer.concat([authData, crypto.createHash('sha256').update(cdata).digest()]), auth.privateKey);
  return {
    id: b64u(auth.credId),
    rawId: b64u(auth.credId),
    type: 'public-key',
    clientExtensionResults: {},
    response: {
      clientDataJSON: b64u(cdata),
      authenticatorData: b64u(authData),
      signature: b64u(signature),
      userHandle: null,
    },
  };
}

// ---------- Tests ----------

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

  // Create an account with a new passkey. Returns the session and recovery codes.
  async function createAccount(name) {
    const auth = makeAuthenticator();
    const opts = await api('POST', '/api/passkey/register/options', null, { name });
    assert.equal(opts.status, 200, JSON.stringify(opts.data));
    const verified = await api('POST', '/api/passkey/register/verify', null, {
      challengeId: opts.data.challengeId,
      response: createCredential(auth, opts.data),
    });
    assert.equal(verified.status, 201, JSON.stringify(verified.data));
    return { auth, token: verified.data.token, user: verified.data.user, recoveryCodes: verified.data.recoveryCodes };
  }

  // Sign in with an existing passkey.
  async function signInWithPasskey(auth) {
    const opts = await api('POST', '/api/passkey/login/options');
    assert.equal(opts.status, 200);
    const verified = await api('POST', '/api/passkey/login/verify', null, {
      challengeId: opts.data.challengeId,
      response: getAssertion(auth, opts.data),
    });
    assert.equal(verified.status, 200, JSON.stringify(verified.data));
    return verified.data;
  }

  try {
    // Health, static files, and auth gates
    assert.equal((await api('GET', '/api/health')).status, 200);
    const home = await fetch(base + '/');
    assert.equal(home.status, 200);
    assert.match(await home.text(), /Dua Wall/);
    assert.equal((await fetch(base + '/../package.json')).status, 404, 'no path traversal');
    assert.equal((await api('GET', '/api/circles')).status, 401);

    // Passkey registration rejects a bad response
    const badOpts = await api('POST', '/api/passkey/register/options', null, { name: 'Mallory' });
    const bad = await api('POST', '/api/passkey/register/verify', null, {
      challengeId: badOpts.data.challengeId,
      response: { id: 'nope', rawId: 'nope', type: 'public-key', clientExtensionResults: {}, response: { clientDataJSON: 'AA', attestationObject: 'AA' } },
    });
    assert.equal(bad.status, 400);
    // A challenge works only once
    const reused = await api('POST', '/api/passkey/register/verify', null, { challengeId: badOpts.data.challengeId, response: {} });
    assert.equal(reused.status, 400, 'challenge is single-use');

    // Create family accounts with passkeys
    const layla = await createAccount('Layla');
    assert.equal(layla.recoveryCodes.length, 8, 'recovery codes issued on account creation');
    const yusuf = await createAccount('Yusuf');
    const omar = await createAccount('Omar');

    // Passkey sign-in works, and a fresh session gets a new token
    const laylaAgain = await signInWithPasskey(layla.auth);
    assert.equal(laylaAgain.user.name, 'Layla');
    assert.notEqual(laylaAgain.token, layla.token);
    layla.token = laylaAgain.token;

    // Create a circle and join it with the code
    const created = await api('POST', '/api/circles', layla.token, { name: 'Family' });
    assert.equal(created.status, 201);
    const circleId = created.data.circle.id;
    const joined = await api('POST', '/api/circles/join', yusuf.token, { code: created.data.circle.code });
    assert.equal(joined.data.circle.members.length, 2);

    // Outsider cannot read the circle
    assert.equal((await api('GET', `/api/circles/${circleId}/posts`, omar.token)).status, 403);

    // Post a dua for Yusuf, Yusuf says Ameen, and Layla makes dua back
    const yusufId = joined.data.circle.members.find((m) => m.name === 'Yusuf').id;
    const forPost = await api('POST', `/api/circles/${circleId}/posts`, layla.token, {
      text: "Ameen for Yusuf's exams. Rabbi zidni 'ilma.",
      forUserId: yusufId,
      farFromHome: true,
    });
    assert.equal(forPost.status, 201);
    const postId = forPost.data.post.id;

    const ameen = await api('POST', `/api/posts/${postId}/ameen`, yusuf.token);
    assert.deepEqual(ameen.data.post.ameenNames, ['Yusuf']);
    assert.deepEqual((await api('POST', `/api/posts/${postId}/ameen`, yusuf.token)).data.post.ameenNames, []);
    await api('POST', `/api/posts/${postId}/ameen`, yusuf.token);

    const madeFor = await api('POST', `/api/posts/${postId}/made-for`, yusuf.token);
    assert.equal(madeFor.data.sentTo, 'Layla');
    assert.equal((await api('POST', `/api/posts/${postId}/made-for`, layla.token)).status, 400);

    // Notifications
    const yusufNotes = await api('GET', '/api/notifications', yusuf.token);
    assert.ok(yusufNotes.data.items.some((n) => n.type === 'posted_for'));
    const laylaNotes = await api('GET', '/api/notifications', layla.token);
    assert.ok(laylaNotes.data.items.some((n) => n.type === 'made_for'));
    assert.equal(laylaNotes.data.unread, 1);
    await api('POST', '/api/notifications/read', layla.token);
    assert.equal((await api('GET', '/api/notifications', layla.token)).data.unread, 0);

    // Photos must be images
    const badPhoto = await api('POST', `/api/circles/${circleId}/posts`, layla.token, {
      text: 'x', photo: 'data:text/html;base64,PGh0bWw+',
    });
    assert.equal(badPhoto.status, 400);

    // Daily dua always returns something usable
    const daily = await api('GET', `/api/circles/${circleId}/daily`, layla.token);
    assert.ok(['seed', 'circle'].includes(daily.data.dua.source));

    // Only the author or circle owner can delete a post
    assert.equal((await api('DELETE', `/api/posts/${postId}`, yusuf.token)).status, 403);
    assert.equal((await api('DELETE', `/api/posts/${postId}`, layla.token)).status, 200);

    // Members can't remove others unless they own the circle
    assert.equal((await api('POST', `/api/circles/${circleId}/remove`, yusuf.token, { userId: layla.user.id })).status, 403);
    const removed = await api('POST', `/api/circles/${circleId}/remove`, layla.token, { userId: yusufId });
    assert.equal(removed.data.circle.members.length, 1);
    await api('POST', '/api/circles/join', yusuf.token, { code: created.data.circle.code });

    // Recovery code signs in on a new device, but only once per code
    const code = layla.recoveryCodes[0];
    const recovered = await api('POST', '/api/recovery/login', null, { code });
    assert.equal(recovered.status, 200, JSON.stringify(recovered.data));
    assert.equal(recovered.data.user.name, 'Layla');
    assert.equal(recovered.data.needsPasskey, false);
    assert.equal((await api('POST', '/api/recovery/login', null, { code })).status, 401, 'code is single-use');
    assert.equal((await api('POST', '/api/recovery/login', null, { code: 'ZZZ' })).status, 400, 'too-short code rejected');
    assert.equal((await api('POST', '/api/recovery/login', null, { code: 'ZZZZ-ZZZZ' })).status, 401, 'unknown code rejected');

    // Adding a passkey on a new device (signed in via recovery)
    const newDevice = makeAuthenticator();
    const addOpts = await api('POST', '/api/passkey/register/options', recovered.data.token, {});
    assert.equal(addOpts.status, 200, JSON.stringify(addOpts.data));
    const added = await api('POST', '/api/passkey/register/verify', null, {
      challengeId: addOpts.data.challengeId,
      response: createCredential(newDevice, addOpts.data),
    });
    assert.equal(added.status, 201, JSON.stringify(added.data));
    assert.equal(added.data.recoveryCodes, undefined, 'no new codes when adding a passkey');
    assert.equal(added.data.user.id, layla.user.id);
    const onNewDevice = await signInWithPasskey(newDevice);
    assert.equal(onNewDevice.user.id, layla.user.id);

    // Regenerating recovery codes needs a session, and replaces old codes
    assert.equal((await api('POST', '/api/recovery/regenerate', null)).status, 401);
    const regen = await api('POST', '/api/recovery/regenerate', onNewDevice.token);
    assert.equal(regen.data.recoveryCodes.length, 8);
    assert.equal((await api('POST', '/api/recovery/login', null, { code: layla.recoveryCodes[1] })).status, 401, 'old codes replaced');

    // Logout ends the session
    await api('POST', '/api/auth/logout', omar.token);
    assert.equal((await api('GET', '/api/me', omar.token)).status, 401);

    // Deleting an account hands ownership of shared circles to another member
    assert.equal((await api('DELETE', '/api/me', layla.token)).status, 200);
    assert.equal((await api('GET', '/api/me', layla.token)).status, 401);
    const after = await api('GET', `/api/circles/${circleId}`, yusuf.token);
    assert.equal(after.data.circle.ownerId, yusuf.user.id, 'ownership passed to remaining member');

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
