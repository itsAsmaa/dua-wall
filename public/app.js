'use strict';

(function () {
  const app = document.getElementById('app');
  const toastEl = document.getElementById('toast');

  const state = {
    token: localStorage.getItem('dw_token'),
    me: null,
    circles: [],
    notifs: { unread: 0, items: [] },
    circle: null,
    posts: [],
    daily: null,
    photo: null,
    cheerUntil: 0,
  };

  const esc = (s) =>
    String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]
    );

  const fmtTime = (iso) =>
    new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });

  let toastTimer = null;
  function toast(message) {
    toastEl.textContent = message;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toastEl.hidden = true), 2600);
  }

  async function api(method, path, body) {
    const headers = { 'Content-Type': 'application/json' };
    if (state.token) headers.Authorization = 'Bearer ' + state.token;
    const res = await fetch(path, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || 'Something went wrong');
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function setSession(token, user) {
    state.token = token;
    state.me = user;
    localStorage.setItem('dw_token', token);
  }

  function clearSession() {
    state.token = null;
    state.me = null;
    localStorage.removeItem('dw_token');
  }

  // ---------- Characters (original, family-friendly SVG illustrations) ----------
  let charCount = 0;

  function characterHTML(kind, mood = 'happy', bubble = '', size = '') {
    const uid = 'c' + ++charCount;
    const skin = `${uid}-skin`;
    const isHijabi = kind === 'hijabi';
    const shirt = isHijabi ? '#6c9bd2' : '#7ab87a';
    const raised = mood === 'dua' || mood === 'cheer';
    const armL = raised ? 'M36 100 Q22 78 40 56' : 'M36 102 Q22 116 28 128';
    const armR = raised
      ? 'M84 100 Q98 78 80 56'
      : mood === 'wave'
        ? 'M84 102 Q106 84 100 64'
        : 'M84 102 Q98 116 92 128';

    const head = isHijabi
      ? `
        <path d="M24 76 Q22 22 60 20 Q98 22 96 76 L96 106 Q60 120 24 106 Z" fill="#8fc7a8"/>
        <ellipse cx="60" cy="60" rx="21" ry="23" fill="url(#${skin})"/>
        <path d="M40 52 Q44 36 60 36 Q76 36 80 52" fill="none" stroke="#6fa98a" stroke-width="2"/>`
      : `
        <ellipse cx="60" cy="60" rx="20" ry="22" fill="url(#${skin})"/>
        <path d="M40 46 Q40 30 60 30 Q80 30 80 46 Q74 38 60 38 Q46 38 40 46 Z" fill="#3a2a2a"/>
        <path d="M42 40 Q60 24 78 40 L78 44 Q60 38 42 44 Z" fill="#ffffff" stroke="#d8d2c4" stroke-width="1"/>`;

    const body = isHijabi
      ? `<path d="M30 146 Q28 96 60 92 Q92 96 90 146 Z" fill="${shirt}"/>`
      : `<path d="M32 146 Q30 98 60 94 Q90 98 88 146 Z" fill="${shirt}"/>`;

    const eyes = `
      <circle cx="52" cy="62" r="2.6" fill="#3a2a2a"/>
      <circle cx="68" cy="62" r="2.6" fill="#3a2a2a"/>
      <circle cx="45" cy="72" r="4" fill="#f4a0a0" opacity="0.6"/>
      <circle cx="75" cy="72" r="4" fill="#f4a0a0" opacity="0.6"/>
      <path d="M53 72 Q60 79 67 72" stroke="#7a3b3b" stroke-width="2.2" fill="none" stroke-linecap="round"/>`;

    const svg = `
      <svg viewBox="0 0 120 150" role="img" aria-label="${isHijabi ? 'Hijabi character' : 'Boy character'}">
        <defs>
          <radialGradient id="${skin}" cx="40%" cy="35%" r="70%">
            <stop offset="0" stop-color="#ffe3c8"/>
            <stop offset="1" stop-color="#e2ad86"/>
          </radialGradient>
        </defs>
        <ellipse cx="60" cy="147" rx="34" ry="5" fill="#000" opacity="0.12"/>
        <path d="${armL}" stroke="${shirt}" stroke-width="11" fill="none" stroke-linecap="round"/>
        <path d="${armR}" stroke="${shirt}" stroke-width="11" fill="none" stroke-linecap="round"/>
        ${body}
        ${head}
        ${eyes}
      </svg>`;

    const bubbleHTML = bubble ? `<div class="bubble">${esc(bubble)}</div>` : '';
    return `<div class="char-wrap ${mood} ${size}">${svg}${bubbleHTML}</div>`;
  }

  // ---------- Views ----------
  function topbarHTML() {
    const unread = state.notifs.unread;
    return `
      <header class="topbar">
        <div class="brand">
          ${characterHTML('hijabi', 'wave', '', 'sm')}
          <h1>Dua Wall</h1>
        </div>
        <div class="topbar-actions">
          <button class="bell" data-action="home" title="Notifications">
            🔔${unread ? `<span class="badge-count">${unread}</span>` : ''}
          </button>
          <button data-action="logout">Sign out</button>
        </div>
      </header>`;
  }

  function renderLogin(error = '') {
    app.innerHTML = `
      <section class="card hero">
        <div class="row" style="justify-content:center;gap:4px">
          ${characterHTML('hijabi', 'wave', '', 'sm')}
          ${characterHTML('boy', 'wave', '', 'sm')}
        </div>
        <h1>Dua Wall</h1>
        <p class="tag">Make dua for the people you love, and say Ameen together.</p>
        <form class="stack" data-form="login">
          <input name="name" placeholder="Your name" required maxlength="60" autocomplete="name">
          <input name="email" type="email" placeholder="Email" required maxlength="120" autocomplete="email">
          <button class="primary" type="submit">Email me a sign-in link</button>
          ${error ? `<p class="error">${esc(error)}</p>` : ''}
        </form>
        <p class="note">We'll email a link that signs you in for 15 minutes. No password needed.</p>
      </section>`;
  }

  function renderCheckEmail(email, devLink) {
    app.innerHTML = `
      <section class="card hero">
        ${characterHTML('boy', 'wave', '', '')}
        <h2>Check your email</h2>
        <p class="tag">If <strong>${esc(email)}</strong> can receive mail, a sign-in link is on its way. The link expires in 15 minutes.</p>
        ${devLink ? `<p class="note">Local testing only: <a href="${esc(devLink)}">open sign-in link</a></p>` : ''}
        <button data-action="backToLogin">Use a different email</button>
      </section>`;
  }

  function notificationsHTML() {
    const { items, unread } = state.notifs;
    const text = (n) =>
      n.type === 'posted_for'
        ? `${esc(n.from)} made a dua for you`
        : `${esc(n.from)} made dua for you`;
    return `
      <section class="card">
        <div class="row" style="justify-content:space-between">
          <h2>Notifications</h2>
          ${unread ? '<button data-action="markRead">Mark all read</button>' : ''}
        </div>
        ${items.length
          ? `<div class="notif-list" style="margin-top:12px">${items
              .map(
                (n) => `
                <div class="notif ${n.read ? '' : 'unread'}">
                  <strong>${text(n)}</strong>
                  ${n.postText ? `<span class="small">${esc(n.postText)}</span>` : ''}
                  <small>${fmtTime(n.createdAt)}</small>
                </div>`
              )
              .join('')}</div>`
          : '<p class="muted">Nothing yet. When someone makes dua for you, it shows up here.</p>'}
      </section>`;
  }

  function renderHome() {
    app.innerHTML = `
      ${topbarHTML()}
      <section class="card">
        <h2>Your circles</h2>
        ${state.circles.length
          ? `<ul class="list">${state.circles
              .map(
                (c) => `
                <li>
                  <button class="linkish" data-action="openCircle" data-id="${esc(c.id)}">
                    <strong>${esc(c.name)}</strong>
                    <span>${c.members.length} members · ${c.postCount} duas</span>
                  </button>
                </li>`
              )
              .join('')}</ul>`
          : '<p class="muted">No circles yet. Create one for your family, or join with a code.</p>'}
      </section>
      <section class="grid2">
        <form class="card stack" data-form="createCircle">
          <h3>Create a circle</h3>
          <input name="name" placeholder="e.g. Hamadneh family" required maxlength="60">
          <button class="primary" type="submit">Create</button>
        </form>
        <form class="card stack" data-form="joinCircle">
          <h3>Join with a code</h3>
          <input name="code" placeholder="6-letter invite code" required maxlength="10">
          <button type="submit">Join</button>
        </form>
      </section>
      ${notificationsHTML()}
      <section class="card row" style="justify-content:space-between">
        <p class="muted small" style="margin:0">Your data stays with you. You can delete your account at any time.</p>
        <button class="danger" data-action="deleteAccount">Delete my account</button>
      </section>`;
  }

  function duaBlockHTML(d) {
    if (d.source === 'circle') {
      const forPart = d.forName ? ` for ${esc(d.forName)}` : '';
      return `
        <p class="dua-meaning" style="white-space:pre-wrap">${esc(d.text)}</p>
        <p class="dua-source">From ${esc(d.authorName)}${forPart} · from your circle this week</p>`;
    }
    return `
      <p class="dua-arabic">${esc(d.arabic)}</p>
      <p class="dua-translit">${esc(d.transliteration)}</p>
      <p class="dua-meaning">${esc(d.translation)}</p>
      <p class="dua-source">${esc(d.source)}</p>`;
  }

  function postHTML(p) {
    const ameenList = p.ameenNames.length
      ? `Ameen from ${p.ameenNames.map(esc).join(', ')}`
      : 'No Ameen yet';
    const forPart = p.forUser ? ` <span class="arrow">→</span> <strong>${esc(p.forUser.name)}</strong>` : '';
    const far = p.farFromHome ? ' <span class="badge">far from home</span>' : '';
    const madeFor =
      p.authorId !== state.me.id
        ? `<button data-action="madeFor" data-id="${esc(p.id)}">I made dua for ${esc(p.author)}</button>`
        : '';
    const del = p.canDelete
      ? `<button class="danger" data-action="deletePost" data-id="${esc(p.id)}">Delete</button>`
      : '';
    return `
      <article class="card post">
        <header>
          <div><strong>${esc(p.author)}</strong>${forPart}${far}</div>
          <time>${fmtTime(p.createdAt)}</time>
        </header>
        ${p.photo ? `<img class="post-photo" src="${p.photo}" alt="Photo shared with this dua">` : ''}
        <p class="dua-text">${esc(p.text)}</p>
        <footer>
          <button class="ameen ${p.ameenedByMe ? 'on' : ''}" data-action="ameen" data-id="${esc(p.id)}">Ameen 🤲</button>
          <span class="muted small">${ameenList}</span>
          ${madeFor}
          ${del}
        </footer>
      </article>`;
  }

  function renderCircle() {
    const c = state.circle;
    const cheering = Date.now() < state.cheerUntil;
    const members = c.members;
    const others = members.filter((m) => m.id !== state.me.id);

    app.innerHTML = `
      ${topbarHTML()}
      <button class="back" data-action="home">← All circles</button>
      <section class="card">
        <h2>${esc(c.name)}</h2>
        <p class="muted small" style="margin:6px 0 0">Invite code <code>${esc(c.code)}</code> · share it with family</p>
        <div class="chips">
          ${members
            .map(
              (m) => `
              <span class="chip">${esc(m.name)}${
                c.isOwner && m.id !== c.ownerId
                  ? ` <button class="x" data-action="removeMember" data-id="${esc(m.id)}" data-name="${esc(m.name)}" title="Remove">×</button>`
                  : ''
              }</span>`
            )
            .join('')}
        </div>
      </section>

      <section class="card daily">
        ${characterHTML('boy', cheering ? 'cheer' : 'happy', cheering ? 'Ameen!' : '', '')}
        <div>
          <p class="label">Dua of the day</p>
          ${duaBlockHTML(state.daily)}
        </div>
      </section>

      <form class="card stack" data-form="post">
        <div class="compose">
          ${characterHTML('hijabi', 'dua', '', 'sm')}
          <div class="stack">
            <h3>Make dua</h3>
            <textarea name="text" rows="3" maxlength="1000" required placeholder="Write a dua in Arabic, English, or both"></textarea>
            <div class="row">
              <select name="forUserId" style="max-width:260px">
                <option value="">For the whole circle</option>
                ${others.map((m) => `<option value="${esc(m.id)}">For ${esc(m.name)}</option>`).join('')}
              </select>
              <label class="check"><input type="checkbox" name="farFromHome"> Far from home</label>
            </div>
            <div class="row">
              <input type="file" name="photo" accept="image/*">
              ${state.photo ? `<img class="preview" src="${state.photo}" alt="Selected photo preview">` : ''}
            </div>
          </div>
        </div>
        <div class="row"><button class="primary" type="submit">Post dua</button></div>
      </form>

      <section class="stack">
        ${state.posts.length
          ? state.posts.map(postHTML).join('')
          : '<p class="muted center">No duas yet. Be the first to make dua for someone.</p>'}
      </section>`;
  }

  // ---------- Data loading ----------
  async function loadHome() {
    const [circles, notifs] = await Promise.all([api('GET', '/api/circles'), api('GET', '/api/notifications')]);
    state.circles = circles.circles;
    state.notifs = notifs;
    renderHome();
  }

  async function openCircle(id) {
    const [circle, posts, daily] = await Promise.all([
      api('GET', `/api/circles/${encodeURIComponent(id)}`),
      api('GET', `/api/circles/${encodeURIComponent(id)}/posts`),
      api('GET', `/api/circles/${encodeURIComponent(id)}/daily`),
    ]);
    state.circle = circle.circle;
    state.posts = posts.posts;
    state.daily = daily.dua;
    renderCircle();
  }

  async function refreshCircle() {
    if (state.circle) await openCircle(state.circle.id);
  }

  async function showError(err) {
    if (err.status === 401) {
      clearSession();
      return renderLogin('Your session ended. Please sign in again.');
    }
    toast(err.message);
  }

  // ---------- Handlers ----------
  const handlers = {
    async logout() {
      try { await api('POST', '/api/auth/logout'); } catch { /* already signed out */ }
      clearSession();
      state.circle = null;
      renderLogin();
    },
    async deleteAccount() {
      if (!confirm('Delete your account? Circles you own will pass to another member, or be deleted if you were alone. This cannot be undone.')) return;
      try {
        await api('DELETE', '/api/me');
        clearSession();
        renderLogin();
        toast('Your account has been deleted.');
      } catch (e) { showError(e); }
    },
    backToLogin() {
      renderLogin();
    },
    async home() {
      state.circle = null;
      try { await loadHome(); } catch (e) { showError(e); }
    },
    async openCircle(el) {
      try { await openCircle(el.dataset.id); } catch (e) { showError(e); }
    },
    async ameen(el) {
      try {
        await api('POST', `/api/posts/${encodeURIComponent(el.dataset.id)}/ameen`);
        state.cheerUntil = Date.now() + 1800;
        await refreshCircle();
        setTimeout(() => refreshCircle(), 1850);
      } catch (e) { showError(e); }
    },
    async madeFor(el) {
      try {
        const res = await api('POST', `/api/posts/${encodeURIComponent(el.dataset.id)}/made-for`);
        toast(`Sent to ${res.sentTo}: you made dua for them`);
      } catch (e) { showError(e); }
    },
    async deletePost(el) {
      if (!confirm('Delete this dua?')) return;
      try {
        await api('DELETE', `/api/posts/${encodeURIComponent(el.dataset.id)}`);
        await refreshCircle();
      } catch (e) { showError(e); }
    },
    async removeMember(el) {
      if (!confirm(`Remove ${el.dataset.name} from this circle?`)) return;
      try {
        await api('POST', `/api/circles/${encodeURIComponent(state.circle.id)}/remove`, { userId: el.dataset.id });
        await refreshCircle();
      } catch (e) { showError(e); }
    },
    async markRead() {
      try {
        await api('POST', '/api/notifications/read');
        await loadHome();
      } catch (e) { showError(e); }
    },
  };

  const formHandlers = {
    async login(form) {
      const data = Object.fromEntries(new FormData(form));
      const res = await api('POST', '/api/auth/request', data);
      renderCheckEmail(data.email, res.devLink);
    },
    async createCircle(form) {
      const { name } = Object.fromEntries(new FormData(form));
      const res = await api('POST', '/api/circles', { name });
      await openCircle(res.circle.id);
      toast('Circle created. Share the invite code.');
    },
    async joinCircle(form) {
      const { code } = Object.fromEntries(new FormData(form));
      const res = await api('POST', '/api/circles/join', { code });
      await openCircle(res.circle.id);
      toast(`Joined ${res.circle.name}`);
    },
    async post(form) {
      const fd = new FormData(form);
      const body = {
        text: fd.get('text'),
        farFromHome: fd.get('farFromHome') === 'on',
      };
      const forUserId = fd.get('forUserId');
      if (forUserId) body.forUserId = forUserId;
      if (state.photo) body.photo = state.photo;
      await api('POST', `/api/circles/${encodeURIComponent(state.circle.id)}/posts`, body);
      state.photo = null;
      toast('Dua posted. Ameen, everyone.');
      await refreshCircle();
    },
  };

  document.addEventListener('click', (event) => {
    const el = event.target.closest('[data-action]');
    if (!el) return;
    const fn = handlers[el.dataset.action];
    if (fn) {
      event.preventDefault();
      fn(el);
    }
  });

  document.addEventListener('submit', async (event) => {
    const form = event.target.closest('[data-form]');
    if (!form) return;
    event.preventDefault();
    const fn = formHandlers[form.dataset.form];
    if (!fn) return;
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    try {
      await fn(form);
    } catch (e) {
      if (form.dataset.form === 'login') renderLogin(e.message);
      else showError(e);
    } finally {
      if (button) button.disabled = false;
    }
  });

  document.addEventListener('change', async (event) => {
    if (event.target.name !== 'photo') return;
    const file = event.target.files[0];
    if (!file) {
      state.photo = null;
      return;
    }
    try {
      state.photo = await readPhoto(file);
      if (state.photo.length > 1500000) {
        state.photo = null;
        event.target.value = '';
        return toast('That photo is too large. Try a smaller one.');
      }
      renderCircle();
    } catch {
      toast('Could not read that photo.');
    }
  });

  function readPhoto(file) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        const max = 1024;
        const scale = Math.min(1, max / Math.max(img.width, img.height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        resolve(canvas.toDataURL('image/jpeg', 0.8));
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error('bad image'));
      };
      img.src = url;
    });
  }

  // ---------- Boot ----------
  async function verifyFromLink() {
    const match = location.hash.match(/verify=([0-9a-f]+)/);
    if (!match) return false;
    history.replaceState(null, '', location.pathname);
    try {
      const res = await api('POST', '/api/auth/verify', { token: match[1] });
      setSession(res.token, res.user);
      await loadHome();
    } catch (e) {
      renderLogin(e.message);
    }
    return true;
  }

  async function boot() {
    if (await verifyFromLink()) return;
    if (!state.token) return renderLogin();
    try {
      state.me = (await api('GET', '/api/me')).user;
      await loadHome();
    } catch (e) {
      if (e.status === 401) {
        clearSession();
        return renderLogin();
      }
      app.innerHTML = `<p class="error center">Could not reach Dua Wall. Please refresh.</p>`;
    }
  }

  boot();
})();
