'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const PUBLIC_DIR = path.join(__dirname, 'public');
const SEED = JSON.parse(fs.readFileSync(path.join(__dirname, 'seed-duas.json'), 'utf8'));
const MAX_BODY_BYTES = 3 * 1024 * 1024;
const MAX_TEXT = 1000;
const MAX_PHOTO_CHARS = 1500000;
const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

let dataFile = path.join(__dirname, 'data.json');
let db = emptyDb();

function emptyDb() {
  return { users: [], sessions: {}, circles: [], posts: [], notifications: [] };
}

function loadDb() {
  try {
    db = { ...emptyDb(), ...JSON.parse(fs.readFileSync(dataFile, 'utf8')) };
  } catch (err) {
    if (err.code !== 'ENOENT') throw err;
    db = emptyDb();
  }
}

function saveDb() {
  const tmp = dataFile + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(db));
  fs.renameSync(tmp, dataFile);
}

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const newId = () => crypto.randomUUID();
const nowIso = () => new Date().toISOString();

function newCode() {
  for (;;) {
    const code = crypto.randomBytes(3).toString('hex').toUpperCase();
    if (!db.circles.some((c) => c.code === code)) return code;
  }
}

function ok(body, status = 200) {
  return { status, body };
}

function send(res, status, body) {
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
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

function authUser(req) {
  const header = req.headers.authorization || '';
  const token = header.startsWith('Bearer ') ? header.slice(7) : '';
  const userId = token ? db.sessions[token] : null;
  const user = userId && db.users.find((u) => u.id === userId);
  if (!user) throw new HttpError(401, 'Please sign in');
  return user;
}

function nameOf(userId) {
  const u = db.users.find((x) => x.id === userId);
  return u ? u.name : 'Someone';
}

function getCircleForMember(circleId, user) {
  const circle = db.circles.find((c) => c.id === circleId);
  if (!circle) throw new HttpError(404, 'Circle not found');
  if (!circle.members.includes(user.id)) {
    throw new HttpError(403, 'You are not in this circle');
  }
  return circle;
}

function findPost(postId) {
  const post = db.posts.find((p) => p.id === postId);
  if (!post) throw new HttpError(404, 'Dua not found');
  return post;
}

function circleSummary(circle, user) {
  return {
    id: circle.id,
    name: circle.name,
    code: circle.code,
    ownerId: circle.ownerId,
    isOwner: circle.ownerId === user.id,
    members: circle.members.map((id) => ({ id, name: nameOf(id) })),
    postCount: db.posts.filter((p) => p.circleId === circle.id).length,
  };
}

function postView(post, user) {
  const circle = db.circles.find((c) => c.id === post.circleId);
  return {
    id: post.id,
    text: post.text,
    photo: post.photo,
    farFromHome: post.farFromHome,
    createdAt: post.createdAt,
    authorId: post.authorId,
    author: nameOf(post.authorId),
    forUser: post.forUserId ? { id: post.forUserId, name: nameOf(post.forUserId) } : null,
    ameenNames: post.ameens.map(nameOf),
    ameenedByMe: post.ameens.includes(user.id),
    canDelete: post.authorId === user.id || (circle && circle.ownerId === user.id),
  };
}

function notify(userId, fromId, postId, type) {
  const exists = db.notifications.some(
    (n) => n.userId === userId && n.fromId === fromId && n.postId === postId && n.type === type
  );
  if (exists) return;
  db.notifications.push({
    id: newId(),
    userId,
    fromId,
    postId,
    type,
    createdAt: nowIso(),
    read: false,
  });
}

function currentPhase(now) {
  const hour = now.getHours();
  if (hour < 5) return 'sahoor';
  if (hour >= 17 && hour < 20) return 'iftar';
  return 'any';
}

function dailyDua(circle, now = new Date()) {
  const day = Math.floor(now.getTime() / 86400000);
  const recent = db.posts.filter(
    (p) => p.circleId === circle.id && now - new Date(p.createdAt) < WEEK_MS
  );
  if (recent.length && day % 2 === 0) {
    const post = recent[day % recent.length];
    return {
      source: 'circle',
      text: post.text,
      authorName: nameOf(post.authorId),
      forName: post.forUserId ? nameOf(post.forUserId) : null,
    };
  }
  const phase = currentPhase(now);
  const pool = SEED.filter((d) => d.phase === phase || d.phase === 'any');
  return { source: 'seed', ...pool[day % pool.length] };
}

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

// Auth
route('POST', '/api/login', async ({ body }) => {
  const name = cleanText(body.name, 60, 'Name');
  const email = cleanText(body.email, 120, 'Email').toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new HttpError(400, 'Enter a valid email');
  }
  let user = db.users.find((u) => u.email === email);
  if (!user) {
    user = { id: newId(), name, email, createdAt: nowIso() };
    db.users.push(user);
  } else {
    user.name = name;
  }
  const token = crypto.randomBytes(24).toString('hex');
  db.sessions[token] = user.id;
  saveDb();
  return ok({ token, user: { id: user.id, name: user.name } });
}, { auth: false });

route('GET', '/api/me', ({ user }) => ok({ user: { id: user.id, name: user.name } }));

route('GET', '/api/health', () => ok({ ok: true }), { auth: false });

// Circles
route('GET', '/api/circles', ({ user }) =>
  ok({
    circles: db.circles
      .filter((c) => c.members.includes(user.id))
      .map((c) => circleSummary(c, user)),
  })
);

route('POST', '/api/circles', ({ body, user }) => {
  const name = cleanText(body.name, 60, 'Circle name');
  const circle = {
    id: newId(),
    name,
    code: newCode(),
    ownerId: user.id,
    members: [user.id],
    createdAt: nowIso(),
  };
  db.circles.push(circle);
  saveDb();
  return ok({ circle: circleSummary(circle, user) }, 201);
});

route('POST', '/api/circles/join', ({ body, user }) => {
  const code = cleanText(body.code, 10, 'Invite code').toUpperCase();
  const circle = db.circles.find((c) => c.code === code);
  if (!circle) throw new HttpError(404, 'No circle with that code');
  if (!circle.members.includes(user.id)) {
    circle.members.push(user.id);
    saveDb();
  }
  return ok({ circle: circleSummary(circle, user) });
});

route('GET', '/api/circles/:id', ({ params, user }) =>
  ok({ circle: circleSummary(getCircleForMember(params.id, user), user) })
);

route('POST', '/api/circles/:id/remove', ({ params, body, user }) => {
  const circle = getCircleForMember(params.id, user);
  if (circle.ownerId !== user.id) {
    throw new HttpError(403, 'Only the circle owner can remove members');
  }
  if (body.userId === circle.ownerId) {
    throw new HttpError(400, "The owner can't be removed");
  }
  circle.members = circle.members.filter((id) => id !== body.userId);
  saveDb();
  return ok({ circle: circleSummary(circle, user) });
});

route('GET', '/api/circles/:id/daily', ({ params, user }) => {
  const circle = getCircleForMember(params.id, user);
  return ok({ dua: dailyDua(circle) });
});

// Posts
route('GET', '/api/circles/:id/posts', ({ params, user }) => {
  const circle = getCircleForMember(params.id, user);
  const posts = db.posts
    .filter((p) => p.circleId === circle.id)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    .map((p) => postView(p, user));
  return ok({ posts });
});

route('POST', '/api/circles/:id/posts', ({ params, body, user }) => {
  const circle = getCircleForMember(params.id, user);
  const text = cleanText(body.text, MAX_TEXT, 'Dua');

  let forUserId = null;
  if (body.forUserId) {
    if (!circle.members.includes(body.forUserId)) {
      throw new HttpError(400, 'That person is not in this circle');
    }
    forUserId = body.forUserId;
  }

  let photo = null;
  if (body.photo) {
    if (
      typeof body.photo !== 'string' ||
      !body.photo.startsWith('data:image/') ||
      body.photo.length > MAX_PHOTO_CHARS
    ) {
      throw new HttpError(400, 'Photo must be an image under 1 MB');
    }
    photo = body.photo;
  }

  const post = {
    id: newId(),
    circleId: circle.id,
    authorId: user.id,
    forUserId,
    text,
    photo,
    farFromHome: Boolean(body.farFromHome),
    ameens: [],
    createdAt: nowIso(),
  };
  db.posts.push(post);
  if (forUserId && forUserId !== user.id) {
    notify(forUserId, user.id, post.id, 'posted_for');
  }
  saveDb();
  return ok({ post: postView(post, user) }, 201);
});

route('DELETE', '/api/posts/:id', ({ params, user }) => {
  const post = findPost(params.id);
  const circle = getCircleForMember(post.circleId, user);
  if (post.authorId !== user.id && circle.ownerId !== user.id) {
    throw new HttpError(403, 'You can only delete your own duas');
  }
  db.posts = db.posts.filter((p) => p.id !== post.id);
  saveDb();
  return ok({ ok: true });
});

route('POST', '/api/posts/:id/ameen', ({ params, user }) => {
  const post = findPost(params.id);
  getCircleForMember(post.circleId, user);
  if (post.ameens.includes(user.id)) {
    post.ameens = post.ameens.filter((id) => id !== user.id);
  } else {
    post.ameens.push(user.id);
  }
  saveDb();
  return ok({ post: postView(post, user) });
});

route('POST', '/api/posts/:id/made-for', ({ params, user }) => {
  const post = findPost(params.id);
  getCircleForMember(post.circleId, user);
  if (post.authorId === user.id) {
    throw new HttpError(400, "You can't make dua for your own post");
  }
  notify(post.authorId, user.id, post.id, 'made_for');
  saveDb();
  return ok({ ok: true, sentTo: nameOf(post.authorId) });
});

// Notifications
route('GET', '/api/notifications', ({ user }) => {
  const mine = db.notifications
    .filter((n) => n.userId === user.id)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    .slice(0, 50);
  return ok({
    unread: mine.filter((n) => !n.read).length,
    items: mine.map((n) => {
      const post = db.posts.find((p) => p.id === n.postId);
      return {
        id: n.id,
        type: n.type,
        from: nameOf(n.fromId),
        createdAt: n.createdAt,
        read: n.read,
        postText: post ? post.text.slice(0, 140) : null,
      };
    }),
  });
});

route('POST', '/api/notifications/read', ({ user }) => {
  db.notifications.forEach((n) => {
    if (n.userId === user.id) n.read = true;
  });
  saveDb();
  return ok({ ok: true });
});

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
    const result = await r.handler({ body, params, user });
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
    res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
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
  dataFile = file || process.env.DATA_FILE || path.join(__dirname, 'data.json');
  loadDb();
  const server = createServer();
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
