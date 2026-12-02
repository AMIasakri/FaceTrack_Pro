/* FaceTrack Pro - admin panel */
(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE_SIZE = 15;
  const state = { att: 1, users: 1 };
  let token = sessionStorage.getItem('ft_token');

  // ---------------------------------------------------------------- API
  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}), Authorization: `Bearer ${token}` };
    try {
      return await FT.json(path, { ...options, headers });
    } catch (error) {
      if (error.status === 401) { logout(); }
      throw error;
    }
  }

  function logout() {
    token = null;
    sessionStorage.removeItem('ft_token');
    $('appView').classList.add('hidden');
    $('loginView').classList.remove('hidden');
  }

  function showApp(email) {
    $('loginView').classList.add('hidden');
    $('appView').classList.remove('hidden');
    $('who').textContent = email;
    loadOverview();
  }

  // -------------------------------------------------------------- login
  $('loginForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    $('loginError').classList.add('hidden');
    try {
      const data = await FT.json('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: $('loginEmail').value, password: $('loginPassword').value }),
      });
      token = data.access_token;
      sessionStorage.setItem('ft_token', token);
      $('loginPassword').value = '';
      showApp($('loginEmail').value);
    } catch (error) {
      FT.banner($('loginError'), 'err', error.message);
    }
  });
  $('logout').addEventListener('click', logout);

  // --------------------------------------------------------------- tabs
  $('tabs').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-tab]');
    if (!button) return;
    document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('active', b === button));
    ['overview', 'attendance', 'users'].forEach((name) =>
      $('tab-' + name).classList.toggle('hidden', name !== button.dataset.tab));
    ({ overview: loadOverview, attendance: loadAttendance, users: loadUsers })[button.dataset.tab]();
  });

  // ---------------------------------------------------------- rendering
  const typeBadge = (type) =>
    type === 'check_in' ? '<span class="badge in">Check in</span>' : '<span class="badge out">Check out</span>';

  function attendanceTable(records) {
    if (!records.length) return '<div class="empty">No attendance records.</div>';
    const rows = records.map((r) => `
      <tr><td>#${r.id}</td><td>${FT.esc(r.user_name)}</td><td>${FT.esc(r.employee_id || '-')}</td>
      <td>${FT.esc(FT.time(r.timestamp))}</td><td>${typeBadge(r.check_type)}</td>
      <td>${(r.similarity * 100).toFixed(1)}%</td></tr>`).join('');
    return `<table><thead><tr><th>ID</th><th>Name</th><th>Employee ID</th><th>Time</th><th>Type</th><th>Match</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function pager(el, total, page, onPage) {
    const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    el.innerHTML = `<span>${total} result${total === 1 ? '' : 's'} · page ${page} of ${pages}</span>
      <span class="btns"><button class="btn small" data-p="${page - 1}" ${page <= 1 ? 'disabled' : ''}>← Prev</button>
      <button class="btn small" data-p="${page + 1}" ${page >= pages ? 'disabled' : ''}>Next →</button></span>`;
    el.querySelectorAll('button[data-p]').forEach((b) => b.addEventListener('click', () => onPage(Number(b.dataset.p))));
  }

  // ----------------------------------------------------------- overview
  async function loadOverview() {
    try {
      const [stats, recent] = await Promise.all([
        api('/api/v1/admin/stats'),
        api('/api/v1/admin/attendance?page_size=8'),
      ]);
      $('sActive').textContent = stats.active_users;
      $('sPending').textContent = stats.pending_users;
      $('sPresent').textContent = stats.present_today;
      $('sToday').textContent = stats.today_attendance;
      $('sWeek').textContent = stats.week_attendance;
      const badge = $('pendingBadge');
      badge.textContent = stats.pending_users;
      badge.classList.toggle('hidden', !stats.pending_users);

      const max = Math.max(1, ...stats.daily.map((d) => d.count));
      $('chart').innerHTML = stats.daily.map((d, i) => `
        <div class="col"><span class="count">${d.count}</span><div class="bar" data-i="${i}"></div>
        <span class="day">${FT.esc(d.date.slice(5))}</span></div>`).join('');
      $('chart').querySelectorAll('.bar').forEach((bar) => {
        bar.style.height = `${Math.round((stats.daily[Number(bar.dataset.i)].count / max) * 100)}px`;
      });
      $('recent').innerHTML = attendanceTable(recent.records);
    } catch (error) { console.error(error); }
  }

  // --------------------------------------------------------- attendance
  function attendanceParams() {
    const p = new URLSearchParams();
    if ($('fFrom').value) p.set('date_from', $('fFrom').value);
    if ($('fTo').value) p.set('date_to', $('fTo').value);
    if ($('fType').value) p.set('check_type', $('fType').value);
    return p;
  }

  async function loadAttendance(page = 1) {
    state.att = page;
    const p = attendanceParams();
    p.set('page', page); p.set('page_size', PAGE_SIZE);
    try {
      const data = await api('/api/v1/admin/attendance?' + p);
      $('attTable').innerHTML = attendanceTable(data.records);
      pager($('attPager'), data.count, page, loadAttendance);
    } catch (error) { $('attTable').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`; }
  }
  $('fApply').addEventListener('click', () => loadAttendance(1));

  $('fExport').addEventListener('click', async () => {
    const response = await fetch(`${FT.origin}/api/v1/admin/attendance/export.csv?${attendanceParams()}`,
      { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok) { alert('Export failed'); return; }
    const url = URL.createObjectURL(await response.blob());
    const link = Object.assign(document.createElement('a'), { href: url, download: 'attendance.csv' });
    document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  });

  // -------------------------------------------------------------- users
  async function loadUsers(page = 1) {
    state.users = page;
    const p = new URLSearchParams({ status: $('uStatus').value, page, page_size: PAGE_SIZE });
    if ($('uSearch').value.trim()) p.set('q', $('uSearch').value.trim());
    try {
      const data = await api('/api/v1/admin/users?' + p);
      if (!data.users.length) { $('userTable').innerHTML = '<div class="empty">No users found.</div>'; }
      else {
        const rows = data.users.map((u) => `
          <tr><td>#${u.id}</td><td>${FT.esc(u.name)}</td><td>${FT.esc(u.email || '-')}</td>
          <td>${FT.esc(u.employee_id || '-')}</td>
          <td>${u.is_active ? '<span class="badge active">Active</span>' : '<span class="badge pending">Pending / disabled</span>'}</td>
          <td>${FT.esc(FT.time(u.created_at))}</td>
          <td class="actions">
            <button class="btn small" data-act="toggle" data-id="${u.id}" data-active="${u.is_active}">${u.is_active ? 'Disable' : 'Approve'}</button>
            <button class="btn small danger" data-act="delete" data-id="${u.id}" data-name="${FT.esc(u.name)}">Delete</button>
          </td></tr>`).join('');
        $('userTable').innerHTML = `<table><thead><tr><th>ID</th><th>Name</th><th>E-mail</th><th>Employee ID</th><th>Status</th><th>Registered</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
      }
      pager($('userPager'), data.count, page, loadUsers);
    } catch (error) { $('userTable').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`; }
  }
  $('uApply').addEventListener('click', () => loadUsers(1));
  $('uSearch').addEventListener('keydown', (e) => { if (e.key === 'Enter') loadUsers(1); });
  $('uStatus').addEventListener('change', () => loadUsers(1));

  $('userTable').addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-act]');
    if (!button) return;
    const id = button.dataset.id;
    try {
      if (button.dataset.act === 'toggle') {
        await api(`/api/v1/admin/users/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ is_active: button.dataset.active !== 'true' }),
        });
      } else if (confirm(`Delete "${button.dataset.name}" with their face data and attendance history? This cannot be undone.`)) {
        await api(`/api/v1/admin/users/${id}`, { method: 'DELETE' });
      } else { return; }
      loadUsers(state.users);
      loadOverview();
    } catch (error) { alert(error.message); }
  });

  // --------------------------------------------------------------- init
  if (token) {
    api('/api/v1/auth/me').then((me) => showApp(me.email)).catch(() => {});
  }
})();
