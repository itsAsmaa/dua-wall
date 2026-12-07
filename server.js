'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { DatabaseSync } = require('node:sqlite');

const PUBLIC_DIR = path.join(__dirname, 'public');
const SEED = JSON.parse(fs.readFileSync(path.join(__dirname, 'seed-duas.json'), 'utf8'));
const MAX_BODY_BYTES = 3 * 1024 * 1024;
const MAX_TEXT = 1000;
const MAX_PHOTO_CHARS = 1500000;
const WEEK_MS = 7 * 24 * 60 * 60 * 1000;
const LINK_TTL_MS = 15 * 60 * 1000;
const SESSION_TTL_MS = 60 * 24 * 60 * 60 * 1000;
const LINK_LIMIT = { max: 5, windowMs: 15 * 60 * 1000 };

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

let db = null;
const linkRequests = new Map();

// ---------- Setup ----------

function openDatabase(file) {
  const conn = new DatabaseSync(file);
  conn.exec('PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;');
  conn.exec(`
    CREATE TABLE IF NOT EXISTS users (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS login_links (
      token_hash TEXT PRIMARY KEY,
      email TEXT NOT NULL,
      name TEXT NOT NULL,
      expires_at INTEGER NOT NULL,
      used INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS sessions (
      token_hash TEXT PRIMARY KEY,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      expires_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS circles (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      code TEXT NOT NULL UNIQUE,
      owner_id TEXT NOT NULL REFERENCES users(id),
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS circle_members (
      circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      joined_at TEXT NOT NULL,
      PRIMARY KEY (circle_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS posts (
      id TEXT PRIMARY KEY,
      circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
      author_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      for_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
      text TEXT NOT NULL,
      photo TEXT,
      far_from_home INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS ameens (
      post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      created_at TEXT NOT NULL,
      PRIMARY KEY (post_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS notifications (
      id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      from_id TEXT NOT NULL,
      post_id TEXT,
      type TEXT NOT NULL,
      created_at TEXT NOT NULL,
      read INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_posts_circle ON posts(circle_id, created_at);
    CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);
  `);
  return conn;
}

// Mailer. Right now this only logs the link to the server console, so nothing
// reaches a real inbox. To send real email, replace this body with a call to
// your email provider (for example Resend, Postmark, or SMTP).
async function sendLoginEmail(to, link) {
  console.log(`[sign-in link] ${to}: ${link}`);
}

// ---------- Helpers ----------

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const newId = () => crypto.randomUUID();
const nowIso = () => new Date().toISOString();
const sha = (value) => crypto.createHash('sha256').update(value).digest('hex');
const randomToken = () => crypto.randomBytes(32).toString('hex');

function newCode() {
  for (;;) {
    const code = crypto.randomBytes(3).toString('hex').toUpperCase();
    if (!db.prepare('SELECT 1 FROM circles WHERE code = ?').get(code)) return code;
  }
}

function ok(body, status = 200) {
  return { status, body };
}

function send(res, status, body) {
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  res.end(JSON.stringify(body));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(new HttpError(413, 'Request is too large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (!chunks.length) return resolve({});
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')));
      } catch {
        reject(new HttpError(400, 'Invalid JSON'));
      }
    });
    req.on('error', reject);
  });
}

function cleanText(value, max, label) {
  if (typeof value !== 'string' || !value.trim()) {
    throw new HttpError(400, `${label} is required`);
  }
  const text = value.trim();
  if (text.length > max) throw new HttpError(400, `${label} is too long`);
  return text;
}

function cleanEmail(value) {
  const email = cleanText(value, 120, 'Email').toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new HttpError(400, 'Enter a valid email');
  return email;
}

function authUser(req) {
  const header = req.headers.authorization || '';
  const token = header.startsWith('Bearer ') ? header.slice(7) : '';
  if (!token) throw new HttpError(401, 'Please sign in');
  const row = db
    .prepare(
      `SELECT u.id, u.name, u.email FROM sessions s JOIN users u ON u.id = s.user_id
       WHERE s.token_hash = ? AND s.expires_at > ?`
    )
    .get(sha(token), Date.now());
  if (!row) throw new HttpError(401, 'Please sign in');
  return row;
}

function nameOf(userId) {
  const row = db.prepare('SELECT name FROM users WHERE id = ?').get(userId);
  return row ? row.name : 'Someone';
}

function isMember(circleId, userId) {
  return Boolean(
    db.prepare('SELECT 1 FROM circle_members WHERE circle_id = ? AND user_id = ?').get(circleId, userId)
  );
}

function getCircleForMember(circleId, user) {
  const circle = db.prepare('SELECT * FROM circles WHERE id = ?').get(circleId);
  if (!circle) throw new HttpError(404, 'Circle not found');
  if (!isMember(circleId, user.id)) throw new HttpError(403, 'You are not in this circle');
  return circle;
}

function membersOf(circleId) {
  return db
    .prepare(
      `SELECT u.id, u.name FROM circle_members m JOIN users u ON u.id = m.user_id
       WHERE m.circle_id = ? ORDER BY m.joined_at`
    )
    .all(circleId);
}

function circleSummary(circle, user) {
  const postCount = db.prepare('SELECT COUNT(*) AS n FROM posts WHERE circle_id = ?').get(circle.id).n;
  return {
    id: circle.id,
    name: circle.name,
    code: circle.code,
    ownerId: circle.owner_id,
    isOwner: circle.owner_id === user.id,
    members: membersOf(circle.id),
    postCount,
  };
}

function findPost(postId) {
  const post = db.prepare('SELECT * FROM posts WHERE id = ?').get(postId);
  if (!post) throw new HttpError(404, 'Dua not found');
  return post;
}

function postView(post, user) {
  const circle = db.prepare('SELECT owner_id FROM circles WHERE id = ?').get(post.circle_id);
  const ameens = db
    .prepare(
      `SELECT u.id, u.name FROM ameens a JOIN users u ON u.id = a.user_id
       WHERE a.post_id = ? ORDER BY a.created_at`
    )
    .all(post.id);
  return {
    id: post.id,
    text: post.text,
    photo: post.photo,
    farFromHome: Boolean(post.far_from_home),
    createdAt: post.created_at,
    authorId: post.author_id,
    author: nameOf(post.author_id),
    forUser: post.for_user_id ? { id: post.for_user_id, name: nameOf(post.for_user_id) } : null,
    ameenNames: ameens.map((a) => a.name),
    ameenedByMe: ameens.some((a) => a.id === user.id),
    canDelete: post.author_id === user.id || (circle && circle.owner_id === user.id),
  };
}

function notify(userId, fromId, postId, type) {
  const exists = db
    .prepare(
      `SELECT 1 FROM notifications WHERE user_id = ? AND from_id = ? AND post_id IS ? AND type = ?`
    )
    .get(userId, fromId, postId, type);
  if (exists) return;
  db.prepare(
    `INSERT INTO notifications (id, user_id, from_id, post_id, type, created_at, read)
     VALUES (?, ?, ?, ?, ?, ?, 0)`
  ).run(newId(), userId, fromId, postId, type, nowIso());
}

function currentPhase(now) {
  const hour = now.getHours();
  if (hour < 5) return 'sahoor';
  if (hour >= 17 && hour < 20) return 'iftar';
  return 'any';
}

function dailyDua(circle, now = new Date()) {
  const day = Math.floor(now.getTime() / 86400000);
  const recent = db
    .prepare('SELECT * FROM posts WHERE circle_id = ? AND created_at > ? ORDER BY created_at')
    .all(circle.id, new Date(now.getTime() - WEEK_MS).toISOString());
  if (recent.length && day % 2 === 0) {
    const post = recent[day % recent.length];
    return {
      source: 'circle',
      text: post.text,
      authorName: nameOf(post.author_id),
      forName: post.for_user_id ? nameOf(post.for_user_id) : null,
    };
  }
  const phase = currentPhase(now);
  const pool = SEED.filter((d) => d.phase === phase || d.phase === 'any');
  return { source: 'seed', ...pool[day % pool.length] };
}

function checkLinkRateLimit(email) {
  const now = Date.now();
  const entry = linkRequests.get(email) || { count: 0, start: now };
  if (now - entry.start > LINK_LIMIT.windowMs) {
    entry.count = 0;
    entry.start = now;
  }
  entry.count += 1;
  linkRequests.set(email, entry);
  if (entry.count > LINK_LIMIT.max) {
    throw new HttpError(429, 'Too many sign-in links. Try again in a few minutes.');
  }
}

// ---------- Routes ----------

const routes = [];

function route(method, pattern, handler, options = {}) {
  const keys = [];
  const source = pattern.replace(/:(\w+)/g, (_, key) => {
    keys.push(key);
    return '([^/]+)';
  });
  routes.push({
    method,
    re: new RegExp('^' + source + '$'),
    keys,
    handler,
    auth: options.auth !== false,
  });
}

// Sign-in by emailed link
route('POST', '/api/auth/request', async ({ body }) => {
  const name = cleanText(body.name, 60, 'Name');
  const email = cleanEmail(body.email);
  checkLinkRateLimit(email);

  const token = randomToken();
  db.prepare(
    'INSERT INTO login_links (token_hash, email, name, expires_at, used) VALUES (?, ?, ?, ?, 0)'
  ).run(sha(token), email, name, Date.now() + LINK_TTL_MS);

  const base = process.env.PUBLIC_URL || 'http://localhost:3000';
  const link = `${base}/#verify=${token}`;
  await sendLoginEmail(email, link);

  const response = { sent: true };
  // Only for local development: returns the link so you can test without email.
  if (process.env.DEV_SHOW_LINKS === '1') response.devLink = link;
  return ok(response);
}, { auth: false });

route('POST', '/api/auth/verify', async ({ body }) => {
  const token = cleanText(body.token, 200, 'Sign-in link');
  const row = db.prepare('SELECT * FROM login_links WHERE token_hash = ?').get(sha(token));
  if (!row || row.used || row.expires_at < Date.now()) {
    throw new HttpError(400, 'This sign-in link has expired. Request a new one.');
  }
  db.prepare('UPDATE login_links SET used = 1 WHERE token_hash = ?').run(sha(token));

  let user = db.prepare('SELECT * FROM users WHERE email = ?').get(row.email);
  if (!user) {
    user = { id: newId(), name: row.name, email: row.email, created_at: nowIso() };
    db.prepare('INSERT INTO users (id, name, email, created_at) VALUES (?, ?, ?, ?)').run(
      user.id, user.name, user.email, user.created_at
    );
  } else if (user.name !== row.name) {
    db.prepare('UPDATE users SET name = ? WHERE id = ?').run(row.name, user.id);
    user.name = row.name;
  }

  const session = randomToken();
  db.prepare('INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)').run(
    sha(session), user.id, Date.now() + SESSION_TTL_MS
  );
  return ok({ token: session, user: { id: user.id, name: user.name } });
}, { auth: false });

route('POST', '/api/auth/logout', ({ req }) => {
  const header = req.headers.authorization || '';
  db.prepare('DELETE FROM sessions WHERE token_hash = ?').run(sha(header.slice(7)));
  return ok({ ok: true });
}, { auth: false });

route('GET', '/api/me', ({ user }) => ok({ user: { id: user.id, name: user.name } }));

route('DELETE', '/api/me', ({ user, req }) => {
  const header = req.headers.authorization || '';
  const token = header.slice(7);
  // Hand circles you own to another member, or delete circles you were alone in.
  const owned = db.prepare('SELECT * FROM circles WHERE owner_id = ?').all(user.id);
  for (const circle of owned) {
    const next = db
      .prepare(
        `SELECT user_id FROM circle_members WHERE circle_id = ? AND user_id != ?
         ORDER BY joined_at LIMIT 1`
      )
      .get(circle.id, user.id);
    if (next) {
      db.prepare('UPDATE circles SET owner_id = ? WHERE id = ?').run(next.user_id, circle.id);
    } else {
      db.prepare('DELETE FROM circles WHERE id = ?').run(circle.id);
    }
  }
  db.prepare('DELETE FROM users WHERE id = ?').run(user.id);
  db.prepare('DELETE FROM sessions WHERE token_hash = ?').run(sha(token));
  return ok({ deleted: true });
});

route('GET', '/api/health', () => ok({ ok: true }), { auth: false });

// Circles
route('GET', '/api/circles', ({ user }) => {
  const circles = db
    .prepare(
      `SELECT c.* FROM circles c JOIN circle_members m ON m.circle_id = c.id
       WHERE m.user_id = ? ORDER BY c.created_at`
    )
    .all(user.id);
  return ok({ circles: circles.map((c) => circleSummary(c, user)) });
});

route('POST', '/api/circles', ({ body, user }) => {
  const name = cleanText(body.name, 60, 'Circle name');
  const circle = { id: newId(), name, code: newCode(), owner_id: user.id, created_at: nowIso() };
  db.prepare('INSERT INTO circles (id, name, code, owner_id, created_at) VALUES (?, ?, ?, ?, ?)').run(
    circle.id, circle.name, circle.code, circle.owner_id, circle.created_at
  );
  db.prepare('INSERT INTO circle_members (circle_id, user_id, joined_at) VALUES (?, ?, ?)').run(
    circle.id, user.id, nowIso()
  );
  return ok({ circle: circleSummary(circle, user) }, 201);
});

route('POST', '/api/circles/join', ({ body, user }) => {
  const code = cleanText(body.code, 10, 'Invite code').toUpperCase();
  const circle = db.prepare('SELECT * FROM circles WHERE code = ?').get(code);
  if (!circle) throw new HttpError(404, 'No circle with that code');
  if (!isMember(circle.id, user.id)) {
    db.prepare('INSERT INTO circle_members (circle_id, user_id, joined_at) VALUES (?, ?, ?)').run(
      circle.id, user.id, nowIso()
    );
  }
  return ok({ circle: circleSummary(circle, user) });
});

route('GET', '/api/circles/:id', ({ params, user }) =>
  ok({ circle: circleSummary(getCircleForMember(params.id, user), user) })
);

route('POST', '/api/circles/:id/remove', ({ params, body, user }) => {
  const circle = getCircleForMember(params.id, user);
  if (circle.owner_id !== user.id) throw new HttpError(403, 'Only the circle owner can remove members');
  if (body.userId === circle.owner_id) throw new HttpError(400, "The owner can't be removed");
  db.prepare('DELETE FROM circle_members WHERE circle_id = ? AND user_id = ?').run(circle.id, body.userId);
  return ok({ circle: circleSummary(circle, user) });
});

route('GET', '/api/circles/:id/daily', ({ params, user }) => {
  const circle = getCircleForMember(params.id, user);
  return ok({ dua: dailyDua(circle) });
});

// Posts
route('GET', '/api/circles/:id/posts', ({ params, user }) => {
  const circle = getCircleForMember(params.id, user);
  const rows = db
    .prepare('SELECT * FROM posts WHERE circle_id = ? ORDER BY created_at DESC LIMIT 200')
    .all(circle.id);
  return ok({ posts: rows.map((p) => postView(p, user)) });
});

route('POST', '/api/circles/:id/posts', ({ params, body, user }) => {
  const circle = getCircleForMember(params.id, user);
  const text = cleanText(body.text, MAX_TEXT, 'Dua');

  let forUserId = null;
  if (body.forUserId) {
    if (!isMember(circle.id, body.forUserId)) throw new HttpError(400, 'That person is not in this circle');
    forUserId = body.forUserId;
  }

  let photo = null;
  if (body.photo) {
    if (typeof body.photo !== 'string' || !body.photo.startsWith('data:image/') || body.photo.length > MAX_PHOTO_CHARS) {
      throw new HttpError(400, 'Photo must be an image under 1 MB');
    }
    photo = body.photo;
  }

  const post = {
    id: newId(),
    circle_id: circle.id,
    author_id: user.id,
    for_user_id: forUserId,
    text,
    photo,
    far_from_home: body.farFromHome ? 1 : 0,
    created_at: nowIso(),
  };
  db.prepare(
    `INSERT INTO posts (id, circle_id, author_id, for_user_id, text, photo, far_from_home, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(post.id, post.circle_id, post.author_id, post.for_user_id, post.text, post.photo, post.far_from_home, post.created_at);
  if (forUserId && forUserId !== user.id) notify(forUserId, user.id, post.id, 'posted_for');
  return ok({ post: postView(post, user) }, 201);
});

route('DELETE', '/api/posts/:id', ({ params, user }) => {
  const post = findPost(params.id);
  const circle = getCircleForMember(post.circle_id, user);
  if (post.author_id !== user.id && circle.owner_id !== user.id) {
    throw new HttpError(403, 'You can only delete your own duas');
  }
  db.prepare('DELETE FROM posts WHERE id = ?').run(post.id);
  return ok({ ok: true });
});

route('POST', '/api/posts/:id/ameen', ({ params, user }) => {
  const post = findPost(params.id);
  getCircleForMember(post.circle_id, user);
  const existing = db.prepare('SELECT 1 FROM ameens WHERE post_id = ? AND user_id = ?').get(post.id, user.id);
  if (existing) {
    db.prepare('DELETE FROM ameens WHERE post_id = ? AND user_id = ?').run(post.id, user.id);
  } else {
    db.prepare('INSERT INTO ameens (post_id, user_id, created_at) VALUES (?, ?, ?)').run(post.id, user.id, nowIso());
  }
  return ok({ post: postView(post, user) });
});

route('POST', '/api/posts/:id/made-for', ({ params, user }) => {
  const post = findPost(params.id);
  getCircleForMember(post.circle_id, user);
  if (post.author_id === user.id) throw new HttpError(400, "You can't make dua for your own post");
  notify(post.author_id, user.id, post.id, 'made_for');
  return ok({ ok: true, sentTo: nameOf(post.author_id) });
});

// Notifications
route('GET', '/api/notifications', ({ user }) => {
  const rows = db
    .prepare('SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 50')
    .all(user.id);
  const unread = rows.filter((n) => !n.read).length;
  return ok({
    unread,
    items: rows.map((n) => {
      const post = n.post_id ? db.prepare('SELECT text FROM posts WHERE id = ?').get(n.post_id) : null;
      return {
        id: n.id,
        type: n.type,
        from: nameOf(n.from_id),
        createdAt: n.created_at,
        read: Boolean(n.read),
        postText: post ? post.text.slice(0, 140) : null,
      };
    }),
  });
});

route('POST', '/api/notifications/read', ({ user }) => {
  db.prepare('UPDATE notifications SET read = 1 WHERE user_id = ?').run(user.id);
  return ok({ ok: true });
});

// ---------- HTTP plumbing ----------

function matchRoute(method, pathname) {
  let pathMatched = false;
  for (const r of routes) {
    const m = r.re.exec(pathname);
    if (!m) continue;
    pathMatched = true;
    if (r.method !== method) continue;
    const params = {};
    r.keys.forEach((k, i) => {
      params[k] = decodeURIComponent(m[i + 1]);
    });
    return { route: r, params };
  }
  return { route: null, pathMatched };
}

async function handleApi(req, res, url) {
  const { route: r, params, pathMatched } = matchRoute(req.method, url.pathname);
  if (!r) {
    return send(res, pathMatched ? 405 : 404, { error: pathMatched ? 'Method not allowed' : 'Not found' });
  }
  try {
    const body = req.method === 'GET' || req.method === 'DELETE' ? {} : await readBody(req);
    const user = r.auth ? authUser(req) : null;
    const result = await r.handler({ req, body, params, user });
    send(res, result.status, result.body);
  } catch (err) {
    if (err instanceof HttpError) return send(res, err.status, { error: err.message });
    console.error(err);
    send(res, 500, { error: 'Something went wrong' });
  }
}

function serveStatic(req, res, url) {
  let pathname;
  try {
    pathname = decodeURIComponent(url.pathname);
  } catch {
    res.writeHead(400);
    return res.end('Bad request');
  }
  const rel = pathname === '/' ? 'index.html' : pathname.replace(/^\/+/, '');
  const file = path.normalize(path.join(PUBLIC_DIR, rel));
  if (!file.startsWith(PUBLIC_DIR + path.sep)) {
    res.writeHead(404);
    return res.end('Not found');
  }
  fs.readFile(file, (err, data) => {
    if (err) {
      res.writeHead(404);
      return res.end('Not found');
    }
    res.writeHead(200, {
      'Content-Type': MIME[path.extname(file)] || 'application/octet-stream',
      'X-Content-Type-Options': 'nosniff',
    });
    res.end(data);
  });
}

function createServer() {
  return http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    if (url.pathname.startsWith('/api/')) return handleApi(req, res, url);
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      res.writeHead(405);
      return res.end();
    }
    return serveStatic(req, res, url);
  });
}

function start({ port = Number(process.env.PORT) || 3000, file } = {}) {
  const dataFile = file || process.env.DATA_FILE || path.join(__dirname, 'data.db');
  db = openDatabase(dataFile);
  const server = createServer();
  // Release the database file when the server closes (required on Windows).
  server.on('close', () => {
    if (db) db.close();
    db = null;
  });
  return new Promise((resolve) => {
    server.listen(port, () => resolve(server));
  });
}

if (require.main === module) {
  start().then((server) => {
    const { port } = server.address();
    console.log(`Dua Wall running at http://localhost:${port}`);
  });
}

module.exports = { start };
