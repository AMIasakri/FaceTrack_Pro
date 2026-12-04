/* FaceTrack Pro - admin panel */
(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE_SIZE = 15;
  const state = { att: 1, users: 1, userMap: new Map(), admin: null };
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

  function showApp(admin) {
    state.admin = admin;
    $('loginView').classList.add('hidden');
    $('appView').classList.remove('hidden');
    $('who').textContent = `${admin.display_name} · ${admin.role}`;
    const firstTab = admin.must_change_password ? 'account' : 'overview';
    document.querySelectorAll('#tabs button[data-tab]').forEach((button) => {
      const name = button.dataset.tab;
      button.classList.toggle(
        'hidden',
        (name === 'management' && admin.role !== 'owner')
          || (admin.must_change_password && name !== 'account'),
      );
      button.classList.toggle('active', name === firstTab);
    });
    ['overview', 'attendance', 'users', 'account', 'management'].forEach((name) =>
      $('tab-' + name).classList.toggle('hidden', name !== firstTab));
    if (admin.must_change_password) {
      FT.banner(
        $('passwordMessage'),
        'warn',
        'Change your temporary password before using the administration panel.',
      );
    } else {
      loadOverview();
    }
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
      showApp(data.admin);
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
    ['overview', 'attendance', 'users', 'account', 'management'].forEach((name) =>
      $('tab-' + name).classList.toggle('hidden', name !== button.dataset.tab));
    ({
      overview: loadOverview,
      attendance: loadAttendance,
      users: loadUsers,
      management: loadManagement,
    })[button.dataset.tab]?.();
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
    photoUrls.forEach((url) => URL.revokeObjectURL(url));
    photoUrls.clear();
    const p = new URLSearchParams({ status: $('uStatus').value, page, page_size: PAGE_SIZE });
    if ($('uSearch').value.trim()) p.set('q', $('uSearch').value.trim());
    try {
      const data = await api('/api/v1/admin/users?' + p);
      state.userMap = new Map(data.users.map((u) => [u.id, u]));
      if (!data.users.length) { $('userTable').innerHTML = '<div class="empty">No users found.</div>'; }
      else {
        const canManage = state.admin.role !== 'auditor';
        const canViewPhotos = state.admin.role !== 'auditor';
        const rows = data.users.map((u) => `
          <tr><td>${u.has_photo && canViewPhotos ? `<img class="avatar" data-photo="${u.id}" alt="Registration photo for ${FT.esc(u.name)}">` : '<span class="avatar">–</span>'}</td>
          <td>${FT.esc(u.name)}</td><td>${FT.esc(u.email || '-')}</td>
          <td>${FT.esc(u.employee_id || '-')}</td>
          <td>${u.is_active ? '<span class="badge active">Active</span>' : '<span class="badge pending">Pending / disabled</span>'}</td>
          <td>${FT.esc(FT.time(u.created_at))}</td>
          <td class="actions">${canManage ? `
            <button class="btn small" data-act="toggle" data-id="${u.id}" data-active="${u.is_active}">${u.is_active ? 'Disable' : 'Approve'}</button>
            <button class="btn small danger" data-act="delete" data-id="${u.id}" data-name="${FT.esc(u.name)}">Delete</button>
          ` : ''}</td></tr>`).join('');
        $('userTable').innerHTML = `<table><thead><tr><th>Photo</th><th>Name</th><th>E-mail</th><th>Employee ID</th><th>Status</th><th>Registered</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
      }
      pager($('userPager'), data.count, page, loadUsers);
      loadThumbs();
    } catch (error) { $('userTable').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`; }
  }
  $('uApply').addEventListener('click', () => loadUsers(1));
  $('uSearch').addEventListener('keydown', (e) => { if (e.key === 'Enter') loadUsers(1); });
  $('uStatus').addEventListener('change', () => loadUsers(1));

  // ------------------------------------------------------------- photos
  const photoUrls = new Map();  // user id -> blob: URL (photos need the Authorization header)

  function forgetPhoto(id) {
    if (photoUrls.has(id)) { URL.revokeObjectURL(photoUrls.get(id)); photoUrls.delete(id); }
  }

  async function photoUrl(id) {
    if (photoUrls.has(id)) return photoUrls.get(id);
    const response = await fetch(`${FT.origin}/api/v1/admin/users/${id}/photo`,
      { headers: { Authorization: `Bearer ${token}` } });
    if (response.status === 401) { logout(); throw new Error('Session expired'); }
    if (!response.ok) throw new Error('No photo');
    const url = URL.createObjectURL(await response.blob());
    photoUrls.set(id, url);
    return url;
  }

  function loadThumbs() {
    $('userTable').querySelectorAll('img[data-photo]').forEach(async (img) => {
      try { img.src = await photoUrl(Number(img.dataset.photo)); } catch { img.removeAttribute('src'); }
    });
  }

  let modalUserId = null;

  async function openModal(id) {
    const user = state.userMap.get(id);
    if (!user) return;
    modalUserId = id;
    $('pmName').textContent = user.name;
    $('pmMeta').textContent = [user.email, user.employee_id, 'registered ' + FT.time(user.created_at)]
      .filter(Boolean).join(' · ');
    $('pmToggle').textContent = user.is_active ? 'Disable user' : 'Approve user';
    $('pmMsg').classList.add('hidden');
    try { $('pmImg').src = await photoUrl(id); } catch { $('pmImg').removeAttribute('src'); }
    $('photoModal').classList.remove('hidden');
  }

  function closeModal() { $('photoModal').classList.add('hidden'); modalUserId = null; }

  $('userTable').addEventListener('click', (event) => {
    const img = event.target.closest('img[data-photo]');
    if (img) openModal(Number(img.dataset.photo));
  });
  $('pmClose').addEventListener('click', closeModal);
  $('photoModal').addEventListener('click', (event) => { if (event.target === $('photoModal')) closeModal(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeModal(); });

  $('pmToggle').addEventListener('click', async () => {
    const user = state.userMap.get(modalUserId);
    if (!user) return;
    try {
      await api(`/api/v1/admin/users/${user.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      closeModal(); loadUsers(state.users); loadOverview();
    } catch (error) { FT.banner($('pmMsg'), 'err', error.message); }
  });

  $('pmDeletePhoto').addEventListener('click', async () => {
    if (!confirm('Delete this photo? The account and face data stay, but the photo cannot be restored.')) return;
    try {
      await api(`/api/v1/admin/users/${modalUserId}/photo`, { method: 'DELETE' });
      forgetPhoto(modalUserId);
      closeModal(); loadUsers(state.users);
    } catch (error) { FT.banner($('pmMsg'), 'err', error.message); }
  });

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
        forgetPhoto(Number(id));
      } else { return; }
      loadUsers(state.users);
      loadOverview();
    } catch (error) { alert(error.message); }
  });

  // ------------------------------------------------------- administration
  async function loadManagement() {
    try {
      const [accounts, audit] = await Promise.all([
        api('/api/v1/admin/admin-accounts'),
        api('/api/v1/admin/audit-logs?page_size=50'),
      ]);
      $('adminAccounts').innerHTML = accounts.accounts.length
        ? `<table><thead><tr><th>Name</th><th>E-mail</th><th>Role</th><th>Status</th><th>Last login</th><th></th></tr></thead><tbody>${
          accounts.accounts.map((account) => `<tr>
            <td>${FT.esc(account.display_name)}</td><td>${FT.esc(account.email)}</td>
            <td>${FT.esc(account.role)}</td>
            <td>${account.is_active ? 'Active' : 'Disabled'}</td>
            <td>${FT.esc(FT.time(account.last_login_at))}</td>
            <td class="actions">
              <select data-admin-role="${account.id}" aria-label="Role for ${FT.esc(account.email)}">
                ${['owner', 'hr', 'auditor'].map((role) => `<option value="${role}" ${role === account.role ? 'selected' : ''}>${role}</option>`).join('')}
              </select>
              <button class="btn small" data-admin-role-save="${account.id}">Save role</button>
              ${account.id !== state.admin.id ? `<button class="btn small" data-admin-toggle="${account.id}" data-active="${account.is_active}">${account.is_active ? 'Disable' : 'Enable'}</button>` : 'Current account'}
            </td>
          </tr>`).join('')
        }</tbody></table>`
        : '<div class="empty">No administrator accounts.</div>';
      $('auditLogs').innerHTML = audit.events.length
        ? `<table><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Details</th></tr></thead><tbody>${
          audit.events.map((event) => `<tr>
            <td>${FT.esc(FT.time(event.created_at))}</td><td>${FT.esc(event.actor_email)}</td>
            <td>${FT.esc(event.action)}</td>
            <td>${FT.esc(event.target_type)} ${FT.esc(event.target_id || '')}</td>
            <td>${FT.esc(JSON.stringify(event.details))}</td>
          </tr>`).join('')
        }</tbody></table>`
        : '<div class="empty">No audit events.</div>';
    } catch (error) {
      $('adminAccounts').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`;
    }
  }

  $('adminCreateForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      await api('/api/v1/admin/admin-accounts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          display_name: $('adminName').value,
          email: $('adminEmail').value,
          password: $('adminPassword').value,
          role: $('adminRole').value,
        }),
      });
      $('adminCreateForm').reset();
      FT.banner($('adminMessage'), 'ok', 'Administrator account created.');
      loadManagement();
    } catch (error) {
      FT.banner($('adminMessage'), 'err', error.message);
    }
  });

  $('adminAccounts').addEventListener('click', async (event) => {
    const roleButton = event.target.closest('button[data-admin-role-save]');
    if (roleButton) {
      const id = roleButton.dataset.adminRoleSave;
      const role = $('adminAccounts').querySelector(`[data-admin-role="${id}"]`).value;
      try {
        await api(`/api/v1/admin/admin-accounts/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role }),
        });
        loadManagement();
      } catch (error) {
        FT.banner($('adminMessage'), 'err', error.message);
      }
      return;
    }
    const button = event.target.closest('button[data-admin-toggle]');
    if (!button) return;
    try {
      await api(`/api/v1/admin/admin-accounts/${button.dataset.adminToggle}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_active: button.dataset.active !== 'true' }),
      });
      loadManagement();
    } catch (error) {
      FT.banner($('adminMessage'), 'err', error.message);
    }
  });

  $('passwordForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      await api('/api/v1/auth/password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_password: $('currentPassword').value,
          new_password: $('newPassword').value,
        }),
      });
      logout();
      FT.banner($('loginError'), 'ok', 'Password changed. Sign in again with your new password.');
      $('passwordForm').reset();
    } catch (error) {
      FT.banner($('passwordMessage'), 'err', error.message);
    }
  });

  // --------------------------------------------------------------- init
  if (token) {
    api('/api/v1/auth/me').then(showApp).catch(() => {});
  }
})();
