/* FaceTrack Pro - admin panel */
(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE_SIZE = 15;
  const state = {
    activeTab: 'overview',
    att: 1,
    users: 1,
    userMap: new Map(),
    admin: null,
    attendanceRequest: 0,
    overviewRequest: 0,
    usersRequest: 0,
    calendarRequest: 0,
    calendarMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  };
  let token = sessionStorage.getItem('ft_token');
  let modalReturnFocus = null;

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
    closeModal();
    $('appView').classList.add('hidden');
    $('loginView').classList.remove('hidden');
  }

  function showApp(admin) {
    state.admin = admin;
    $('loginView').classList.add('hidden');
    $('appView').classList.remove('hidden');
    $('who').textContent = `${admin.display_name} · ${admin.role.toUpperCase()}`;
    const firstTab = admin.must_change_password ? 'account' : 'overview';
    document.querySelectorAll('#tabs button[data-tab]').forEach((button) => {
      const name = button.dataset.tab;
      button.classList.toggle(
        'hidden',
        (name === 'management' && admin.role !== 'owner')
          || (name === 'calendar' && admin.role === 'auditor')
          || (admin.must_change_password && name !== 'account'),
      );
    });
    activateTab(firstTab);
    if (admin.must_change_password) {
      FT.banner(
        $('passwordMessage'),
        'warn',
        'Change your temporary password before using the administration panel.',
      );
    }
  }

  function activateTab(name, focus = false) {
    const button = document.querySelector(`#tabs [data-tab="${name}"]`);
    if (!button || button.classList.contains('hidden')) return;
    state.activeTab = name;
    document.querySelectorAll('#tabs button[data-tab]').forEach((tab) => {
      const active = tab === button;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    ['overview', 'attendance', 'users', 'calendar', 'account', 'management'].forEach((tabName) => {
      const panel = $('tab-' + tabName);
      const active = tabName === name;
      panel.classList.toggle('hidden', !active);
      panel.setAttribute('aria-hidden', String(!active));
    });
    if (focus) button.focus();
    if (state.admin && !state.admin.must_change_password) {
      ({
        overview: loadOverview,
        attendance: loadAttendance,
        users: loadUsers,
        calendar: loadCalendar,
        management: loadManagement,
      })[name]?.();
    }
  }

  function setPasswordVisibility(button, visible) {
    const input = $(button.dataset.togglePassword);
    if (!input) return;
    input.type = visible ? 'text' : 'password';
    button.textContent = visible ? 'Hide' : 'Show';
    button.setAttribute('aria-label', `${visible ? 'Hide' : 'Show'} password`);
    button.setAttribute('aria-pressed', String(visible));
  }

  document.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-toggle-password]');
    if (!button) return;
    setPasswordVisibility(button, button.getAttribute('aria-pressed') !== 'true');
  });

  document.addEventListener('reset', (event) => {
    event.target.querySelectorAll('button[data-toggle-password]').forEach((button) => {
      setPasswordVisibility(button, false);
    });
    if (event.target.id === 'passwordForm') $('confirmPassword').setCustomValidity('');
    if (event.target.id === 'adminCreateForm') $('adminPasswordConfirm').setCustomValidity('');
  });

  function validatePasswordConfirmation() {
    const newPassword = $('newPassword').value;
    const confirmation = $('confirmPassword');
    confirmation.setCustomValidity(
      confirmation.value && confirmation.value !== newPassword
        ? 'New passwords do not match.'
        : '',
    );
  }
  $('newPassword').addEventListener('input', validatePasswordConfirmation);
  $('confirmPassword').addEventListener('input', validatePasswordConfirmation);

  function validateAdminPasswordConfirmation() {
    const password = $('adminPassword').value;
    const confirmation = $('adminPasswordConfirm');
    confirmation.setCustomValidity(
      confirmation.value && confirmation.value !== password
        ? 'Temporary passwords do not match.'
        : '',
    );
  }
  $('adminPassword').addEventListener('input', validateAdminPasswordConfirmation);
  $('adminPasswordConfirm').addEventListener('input', validateAdminPasswordConfirmation);

  // -------------------------------------------------------------- login
  $('loginForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    $('loginError').classList.add('hidden');
    const submit = $('loginSubmit');
    submit.disabled = true;
    submit.textContent = 'Signing in…';
    try {
      const data = await FT.json('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: $('loginEmail').value,
          password: $('loginPassword').value,
          mfa_code: $('loginMfaCode').value || null,
        }),
      });
      token = data.access_token;
      sessionStorage.setItem('ft_token', token);
      $('loginPassword').value = '';
      showApp(data.admin);
    } catch (error) {
      if (error.message === 'MFA_SETUP_REQUIRED') {
        try {
          const setup = await FT.json('/api/v1/auth/mfa/setup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              email: $('loginEmail').value,
              password: $('loginPassword').value,
            }),
          });
          $('mfaSecret').value = setup.secret;
          $('mfaSetupPanel').classList.remove('hidden');
          FT.banner(
            $('loginError'),
            'ok',
            'Add the secret to your authenticator app, then enter the 6-digit code.',
          );
          return;
        } catch (setupError) {
          FT.banner($('loginError'), 'err', setupError.message);
          return;
        }
      }
      FT.banner($('loginError'), 'err', error.message);
    } finally {
      submit.disabled = false;
      submit.textContent = 'Sign in';
    }
  });
  $('mfaConfirm').addEventListener('click', async () => {
    try {
      await FT.json('/api/v1/auth/mfa/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: $('loginEmail').value,
          password: $('loginPassword').value,
          code: $('mfaSetupCode').value,
        }),
      });
      $('loginMfaCode').value = $('mfaSetupCode').value;
      $('mfaSetupPanel').classList.add('hidden');
      FT.banner($('loginError'), 'ok', 'MFA enabled. Sign in again with the authenticator code.');
      $('loginPassword').value = '';
    } catch (error) {
      FT.banner($('loginError'), 'err', error.message);
    }
  });
  $('logout').addEventListener('click', logout);

  // --------------------------------------------------------------- tabs
  $('tabs').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-tab]');
    if (!button) return;
    activateTab(button.dataset.tab);
  });
  $('tabs').addEventListener('keydown', (event) => {
    const tabs = [...$('tabs').querySelectorAll('button[data-tab]:not(.hidden)')];
    const current = tabs.indexOf(event.target.closest('button[data-tab]'));
    if (current < 0) return;
    let next = current;
    if (event.key === 'ArrowRight') next = (current + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (current - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;
    event.preventDefault();
    activateTab(tabs[next].dataset.tab, true);
  });
  $('refresh').addEventListener('click', () => activateTab(state.activeTab));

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
    const pages = Math.ceil(total / PAGE_SIZE);
    const displayPage = pages ? page : 0;
    el.innerHTML = `<span>${total} result${total === 1 ? '' : 's'} · page ${displayPage} of ${pages}</span>
      <span class="btns"><button class="btn small" data-p="${page - 1}" ${page <= 1 ? 'disabled' : ''}>← Prev</button>
      <button class="btn small" data-p="${page + 1}" ${page >= pages ? 'disabled' : ''}>Next →</button></span>`;
    el.querySelectorAll('button[data-p]').forEach((b) => b.addEventListener('click', () => onPage(Number(b.dataset.p))));
  }

  // ----------------------------------------------------------- overview
  async function loadOverview() {
    const requestId = ++state.overviewRequest;
    const panel = $('tab-overview');
    panel.setAttribute('aria-busy', 'true');
    $('overviewMessage').classList.add('hidden');
    try {
      const [stats, recent] = await Promise.all([
        api('/api/v1/admin/stats'),
        api('/api/v1/admin/attendance?page_size=8'),
      ]);
      if (requestId !== state.overviewRequest) return;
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
    } catch (error) {
      if (requestId === state.overviewRequest) {
        FT.banner($('overviewMessage'), 'err', `Could not load the overview: ${error.message}`);
      }
    } finally {
      if (requestId === state.overviewRequest) panel.setAttribute('aria-busy', 'false');
    }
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
    const requestId = ++state.attendanceRequest;
    state.att = page;
    const p = attendanceParams();
    p.set('page', page); p.set('page_size', PAGE_SIZE);
    $('attTable').innerHTML = '<div class="loading">Loading attendance…</div>';
    $('attTable').setAttribute('aria-busy', 'true');
    try {
      const data = await api('/api/v1/admin/attendance?' + p);
      if (requestId !== state.attendanceRequest) return;
      $('attTable').innerHTML = attendanceTable(data.records);
      pager($('attPager'), data.count, page, loadAttendance);
    } catch (error) {
      if (requestId === state.attendanceRequest) {
        $('attTable').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`;
      }
    } finally {
      if (requestId === state.attendanceRequest) $('attTable').setAttribute('aria-busy', 'false');
    }
  }
  function validDateRange() {
    const hasInvalidRange = $('fFrom').value && $('fTo').value && $('fFrom').value > $('fTo').value;
    $('fTo').setCustomValidity(hasInvalidRange ? 'End date must be on or after the start date.' : '');
    if (hasInvalidRange) $('fTo').reportValidity();
    return !hasInvalidRange;
  }
  $('fApply').addEventListener('click', () => {
    if (validDateRange()) loadAttendance(1);
  });
  $('fFrom').addEventListener('change', validDateRange);
  $('fTo').addEventListener('change', validDateRange);
  $('fClear').addEventListener('click', () => {
    $('fFrom').value = '';
    $('fTo').value = '';
    $('fTo').setCustomValidity('');
    $('fType').value = '';
    $('exportMessage').classList.add('hidden');
    loadAttendance(1);
  });

  $('fExport').addEventListener('click', async () => {
    if (!validDateRange()) return;
    const button = $('fExport');
    button.disabled = true;
    $('exportMessage').classList.add('hidden');
    try {
      const response = await fetch(`${FT.origin}/api/v1/admin/attendance/export.csv?${attendanceParams()}`,
        { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) {
        if (response.status === 401) logout();
        let detail = `Export failed (${response.status})`;
        try {
          const data = await response.json();
          detail = data.detail || detail;
        } catch { /* The response may not contain JSON. */ }
        throw new Error(detail);
      }
      const url = URL.createObjectURL(await response.blob());
      const link = Object.assign(document.createElement('a'), { href: url, download: 'attendance.csv' });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      FT.banner($('exportMessage'), 'ok', 'Attendance export downloaded.');
    } catch (error) {
      FT.banner($('exportMessage'), 'err', error.message);
    } finally {
      button.disabled = false;
    }
  });

  // -------------------------------------------------------------- users
  async function loadUsers(page = 1) {
    const requestId = ++state.usersRequest;
    state.users = page;
    photoUrls.forEach((url) => URL.revokeObjectURL(url));
    photoUrls.clear();
    const p = new URLSearchParams({ status: $('uStatus').value, page, page_size: PAGE_SIZE });
    if ($('uSearch').value.trim()) p.set('q', $('uSearch').value.trim());
    $('userTable').innerHTML = '<div class="loading">Loading users…</div>';
    $('userTable').setAttribute('aria-busy', 'true');
    $('userPager').replaceChildren();
    try {
      const data = await api('/api/v1/admin/users?' + p);
      if (requestId !== state.usersRequest) return;
      state.userMap = new Map(data.users.map((u) => [u.id, u]));
      if (!data.users.length) { $('userTable').innerHTML = '<div class="empty">No users found.</div>'; }
      else {
        const canManage = state.admin.role !== 'auditor';
        const canViewPhotos = state.admin.role !== 'auditor';
        const rows = data.users.map((u) => `
          <tr><td>${u.has_photo && canViewPhotos ? `<button class="photo-button" type="button" data-photo="${u.id}" aria-label="View registration photo for ${FT.esc(u.name)}"><img class="avatar" data-photo="${u.id}" alt=""></button>` : '<span class="avatar" aria-label="No photo">–</span>'}</td>
          <td>${FT.esc(u.name)}</td><td>${FT.esc(u.email || '-')}</td>
          <td>${FT.esc(u.employee_id || '-')}</td>
          <td>${u.is_archived ? '<span class="badge">Archived</span>' : u.is_active ? '<span class="badge active">Active</span>' : '<span class="badge pending">Pending / disabled</span>'}</td>
          <td>${FT.esc(FT.time(u.created_at))}</td>
          <td class="actions">${canManage ? `
            ${u.is_archived ? '' : `<button class="btn small" data-act="toggle" data-id="${u.id}" data-active="${u.is_active}">${u.is_active ? 'Disable' : 'Approve'}</button>
            <button class="btn small" data-act="archive" data-id="${u.id}" data-name="${FT.esc(u.name)}">Archive</button>`}
            <button class="btn small danger" data-act="delete" data-id="${u.id}" data-name="${FT.esc(u.name)}">Delete</button>
          ` : ''}</td></tr>`).join('');
        $('userTable').innerHTML = `<table><thead><tr><th>Photo</th><th>Name</th><th>E-mail</th><th>Employee ID</th><th>Status</th><th>Registered</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
      }
      pager($('userPager'), data.count, page, loadUsers);
      loadThumbs(requestId);
    } catch (error) {
      if (requestId === state.usersRequest) {
        $('userTable').innerHTML = `<div class="empty">${FT.esc(error.message)}</div>`;
      }
    } finally {
      if (requestId === state.usersRequest) $('userTable').setAttribute('aria-busy', 'false');
    }
  }
  $('uApply').addEventListener('click', () => loadUsers(1));
  $('uSearch').addEventListener('keydown', (e) => { if (e.key === 'Enter') loadUsers(1); });
  $('uStatus').addEventListener('change', () => loadUsers(1));
  $('uClear').addEventListener('click', () => {
    $('uSearch').value = '';
    $('uStatus').value = 'all';
    $('userMessage').classList.add('hidden');
    loadUsers(1);
  });

  // ----------------------------------------------------------- calendar
  const calendarGridWeekdays = ['Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];
  const pythonWeekdayOrder = [5, 6, 0, 1, 2, 3, 4];
  const employeeOptions = new Map();
  let selectedEmployeeId = null;
  let employeeSearchRequest = 0;

  function localDateKey(date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  }

  function parseCalendarDate(value) {
    const [year, month, day] = value.split('-').map(Number);
    return new Date(year, month - 1, day);
  }

  function calendarScheduleText(settings) {
    const days = pythonWeekdayOrder
      .filter((weekday) => settings.work_days.includes(weekday))
      .map((weekday) => calendarGridWeekdays[pythonWeekdayOrder.indexOf(weekday)]);
    return `${days.join(', ')} · ${settings.start_time}–${settings.end_time}`;
  }

  function fillScheduleForm(settings) {
    document.querySelectorAll('#calendarScheduleForm input[name="workDay"]').forEach((input) => {
      input.checked = settings.work_days.includes(Number(input.value));
    });
    $('workStartTime').value = settings.start_time;
    $('workEndTime').value = settings.end_time;
  }

  function renderCalendar(data) {
    const monthStart = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth(), 1);
    const monthEnd = new Date(state.calendarMonth.getFullYear(), state.calendarMonth.getMonth() + 1, 0);
    $('calendarMonth').textContent = new Intl.DateTimeFormat('en-US', {
      month: 'long',
      year: 'numeric',
    }).format(monthStart);
    $('calendarHours').textContent = `Working days / hours: ${calendarScheduleText(data.settings)} · ${data.timezone}`;
    fillScheduleForm(data.settings);

    const eventsByDate = new Map();
    const addEvent = (day, event) => {
      if (!eventsByDate.has(day)) eventsByDate.set(day, []);
      eventsByDate.get(day).push(event);
    };
    data.holidays.forEach((holiday) => {
      addEvent(holiday.holiday_date, { kind: 'holiday', label: holiday.name });
    });
    data.leaves.forEach((leave) => {
      let day = parseCalendarDate(leave.start_date);
      const lastDay = parseCalendarDate(leave.end_date);
      while (day <= lastDay) {
        addEvent(localDateKey(day), {
          kind: 'leave',
          label: leave.user_name,
        });
        day.setDate(day.getDate() + 1);
      }
    });

    const gridStart = new Date(monthStart);
    gridStart.setDate(gridStart.getDate() - ((gridStart.getDay() + 1) % 7));
    const daysInGrid = Math.ceil((((monthStart.getDay() + 1) % 7) + monthEnd.getDate()) / 7) * 7;
    const headers = `<div class="calendar-row" role="row">${calendarGridWeekdays.map((day) => `
      <div class="calendar-weekday" role="columnheader">${day.slice(0, 3)}</div>`).join('')}</div>`;
    const cells = Array.from({ length: daysInGrid }, (_unused, index) => {
      const day = new Date(gridStart);
      day.setDate(gridStart.getDate() + index);
      const key = localDateKey(day);
      const events = eventsByDate.get(key) || [];
      const weekday = (day.getDay() + 6) % 7;
      const classes = [
        'calendar-day',
        day.getMonth() === monthStart.getMonth() ? '' : 'other-month',
        key === localDateKey(new Date()) ? 'today' : '',
        data.settings.work_days.includes(weekday) ? 'working-day' : '',
      ].filter(Boolean).join(' ');
      const visibleEvents = events.slice(0, 2).map((event) => `
        <span class="calendar-event ${event.kind}" title="${FT.esc(event.label)}">${FT.esc(event.label)}</span>`).join('');
      const more = events.length > 2
        ? `<span class="calendar-more">+${events.length - 2} more</span>`
        : '';
      return `<div class="${classes}" role="gridcell" aria-label="${key}${events.length ? `, ${events.length} calendar events` : ''}">
        <span class="calendar-date">${day.getDate()}</span>${visibleEvents}${more}</div>`;
    });
    const weeks = Array.from({ length: daysInGrid / 7 }, (_unused, week) => `
      <div class="calendar-row" role="row">${cells.slice(week * 7, week * 7 + 7).join('')}</div>`).join('');
    $('calendarGrid').innerHTML = `${headers}${weeks}`;

    const rows = [
      ...data.leaves.map((leave) => ({
        id: leave.id,
        kind: 'leave',
        person: `${leave.user_name}${leave.employee_id ? ` · ${leave.employee_id}` : ''}`,
        date: leave.start_date === leave.end_date
          ? leave.start_date
          : `${leave.start_date} – ${leave.end_date}`,
      })),
      ...data.holidays.map((holiday) => ({
        id: holiday.id,
        kind: 'holiday',
        person: holiday.name,
        date: holiday.holiday_date,
      })),
    ].sort((a, b) => a.date.localeCompare(b.date));
    $('calendarEntries').innerHTML = rows.length
      ? `<table><thead><tr><th>Type</th><th>Employee / event</th><th>Date</th>${state.admin.role === 'auditor' ? '' : '<th></th>'}</tr></thead><tbody>${
        rows.map((row) => `<tr>
          <td>${row.kind === 'leave' ? 'Leave' : 'Company holiday'}</td>
          <td>${FT.esc(row.person)}</td><td>${FT.esc(row.date)}</td>
          ${state.admin.role === 'auditor' ? '' : `<td class="actions"><button class="btn small danger" data-calendar-delete="${row.kind}" data-id="${row.id}">Remove</button></td>`}
        </tr>`).join('')
      }</tbody></table>`
      : '<div class="empty">No leave or holidays for this month.</div>';
  }

  async function loadCalendar() {
    const requestId = ++state.calendarRequest;
    const year = state.calendarMonth.getFullYear();
    const month = state.calendarMonth.getMonth();
    const startDate = localDateKey(new Date(year, month, 1));
    const endDate = localDateKey(new Date(year, month + 1, 0));
    $('calendarMessage').classList.add('hidden');
    $('calendarGrid').setAttribute('aria-busy', 'true');
    try {
      const data = await api(`/api/v1/admin/calendar?start_date=${startDate}&end_date=${endDate}`);
      if (requestId === state.calendarRequest) renderCalendar(data);
    } catch (error) {
      if (requestId === state.calendarRequest) {
        FT.banner($('calendarMessage'), 'err', `Could not load the company calendar: ${error.message}`);
      }
    } finally {
      if (requestId === state.calendarRequest) $('calendarGrid').setAttribute('aria-busy', 'false');
    }
  }

  $('calendarPrev').addEventListener('click', () => {
    state.calendarMonth.setMonth(state.calendarMonth.getMonth() - 1);
    loadCalendar();
  });
  $('calendarNext').addEventListener('click', () => {
    state.calendarMonth.setMonth(state.calendarMonth.getMonth() + 1);
    loadCalendar();
  });
  $('calendarToday').addEventListener('click', () => {
    state.calendarMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
    loadCalendar();
  });

  $('leaveEmployeeSearch').addEventListener('input', async (event) => {
    const query = event.target.value.trim();
    selectedEmployeeId = employeeOptions.has(query) ? employeeOptions.get(query) : null;
    const requestId = ++employeeSearchRequest;
    if (query.length < 2 || selectedEmployeeId !== null) return;
    try {
      const data = await api(`/api/v1/admin/calendar/employees?q=${encodeURIComponent(query)}`);
      if (requestId !== employeeSearchRequest) return;
      employeeOptions.clear();
      $('calendarEmployeeOptions').replaceChildren();
      data.employees.forEach((employee) => {
        const label = `${employee.name}${employee.employee_id ? ` · ${employee.employee_id}` : ''} (#${employee.id})`;
        employeeOptions.set(label, employee.id);
        const option = document.createElement('option');
        option.value = label;
        $('calendarEmployeeOptions').append(option);
      });
    } catch (error) {
      FT.banner($('calendarMessage'), 'err', `Could not search employees: ${error.message}`);
    }
  });

  $('leaveForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const employeeId = selectedEmployeeId;
    if (!employeeId) {
      FT.banner($('calendarMessage'), 'err', 'Select an employee from the search suggestions.');
      return;
    }
    try {
      await api('/api/v1/admin/calendar/leaves', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: employeeId,
          start_date: $('leaveStart').value,
          end_date: $('leaveEnd').value,
        }),
      });
      $('leaveForm').reset();
      selectedEmployeeId = null;
      FT.banner($('calendarMessage'), 'ok', 'Approved leave added to the company calendar.');
      loadCalendar();
    } catch (error) {
      FT.banner($('calendarMessage'), 'err', error.message);
    }
  });

  $('holidayForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      await api('/api/v1/admin/calendar/holidays', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          holiday_date: $('holidayDate').value,
          name: $('holidayName').value,
        }),
      });
      $('holidayForm').reset();
      FT.banner($('calendarMessage'), 'ok', 'Company holiday added to the calendar.');
      loadCalendar();
    } catch (error) {
      FT.banner($('calendarMessage'), 'err', error.message);
    }
  });

  $('calendarScheduleForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const workDays = [...document.querySelectorAll('#calendarScheduleForm input[name="workDay"]:checked')]
      .map((input) => Number(input.value));
    try {
      await api('/api/v1/admin/calendar/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          work_days: workDays,
          start_time: $('workStartTime').value,
          end_time: $('workEndTime').value,
        }),
      });
      FT.banner($('calendarMessage'), 'ok', 'Company work schedule saved.');
      loadCalendar();
    } catch (error) {
      FT.banner($('calendarMessage'), 'err', error.message);
    }
  });

  $('calendarEntries').addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-calendar-delete]');
    if (!button) return;
    const kind = button.dataset.calendarDelete;
    const label = kind === 'leave' ? 'leave entry' : 'company holiday';
    if (!confirm(`Remove this ${label} from the company calendar?`)) return;
    try {
      await api(`/api/v1/admin/calendar/${kind === 'leave' ? 'leaves' : 'holidays'}/${button.dataset.id}`, {
        method: 'DELETE',
      });
      FT.banner($('calendarMessage'), 'ok', `${label[0].toUpperCase()}${label.slice(1)} removed.`);
      loadCalendar();
    } catch (error) {
      FT.banner($('calendarMessage'), 'err', error.message);
    }
  });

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

  function loadThumbs(requestId) {
    $('userTable').querySelectorAll('img[data-photo]').forEach(async (img) => {
      try {
        const url = await photoUrl(Number(img.dataset.photo));
        if (requestId === state.usersRequest && img.isConnected) img.src = url;
      } catch {
        if (img.isConnected) img.alt = 'Registration photo unavailable';
      }
    });
  }

  let modalUserId = null;

  async function openModal(id, opener) {
    const user = state.userMap.get(id);
    if (!user) return;
    modalReturnFocus = opener;
    modalUserId = id;
    $('pmName').textContent = user.name;
    $('pmMeta').textContent = [user.email, user.employee_id, 'registered ' + FT.time(user.created_at)]
      .filter(Boolean).join(' · ');
    $('pmToggle').textContent = user.is_active ? 'Disable user' : 'Approve user';
    $('pmMsg').classList.add('hidden');
    $('photoModal').classList.remove('hidden');
    $('pmImg').removeAttribute('src');
    $('pmImg').alt = 'Loading registration photo';
    $('pmClose').focus();
    try {
      const url = await photoUrl(id);
      if (modalUserId === id) {
        $('pmImg').src = url;
        $('pmImg').alt = `Registration photo for ${user.name}`;
      }
    } catch {
      if (modalUserId === id) {
        $('pmImg').alt = 'Registration photo unavailable';
        FT.banner($('pmMsg'), 'err', 'Could not load this registration photo.');
      }
    }
  }

  function closeModal() {
    if ($('photoModal').classList.contains('hidden')) return;
    $('photoModal').classList.add('hidden');
    modalUserId = null;
    if (modalReturnFocus?.isConnected) modalReturnFocus.focus();
    modalReturnFocus = null;
  }

  $('userTable').addEventListener('click', (event) => {
    const photoButton = event.target.closest('button[data-photo]');
    if (photoButton) openModal(Number(photoButton.dataset.photo), photoButton);
  });
  $('pmClose').addEventListener('click', closeModal);
  $('photoModal').addEventListener('click', (event) => { if (event.target === $('photoModal')) closeModal(); });
  document.addEventListener('keydown', (event) => {
    if ($('photoModal').classList.contains('hidden')) return;
    if (event.key === 'Escape') {
      closeModal();
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = [...$('photoModal').querySelectorAll('button:not(:disabled)')];
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  $('pmToggle').addEventListener('click', async () => {
    const user = state.userMap.get(modalUserId);
    if (!user) return;
    try {
      await api(`/api/v1/admin/users/${user.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      closeModal();
      FT.banner($('userMessage'), 'ok', `User ${user.is_active ? 'disabled' : 'approved'}.`);
      loadUsers(state.users); loadOverview();
    } catch (error) { FT.banner($('pmMsg'), 'err', error.message); }
  });

  $('pmDeletePhoto').addEventListener('click', async () => {
    if (!confirm('Delete this photo? The account and face data stay, but the photo cannot be restored.')) return;
    try {
      await api(`/api/v1/admin/users/${modalUserId}/photo`, { method: 'DELETE' });
      forgetPhoto(modalUserId);
      closeModal();
      FT.banner($('userMessage'), 'ok', 'Registration photo deleted.');
      loadUsers(state.users);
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
      } else if (button.dataset.act === 'archive') {
        if (!confirm(`Archive "${button.dataset.name}"? Their face template and photo will be removed; identity and attendance history will be kept.`)) return;
        await api(`/api/v1/admin/users/${id}/archive`, { method: 'POST' });
        forgetPhoto(Number(id));
        FT.banner($('userMessage'), 'ok', 'User archived; face data removed and attendance history retained.');
      } else if (button.dataset.act === 'delete' && confirm(`Permanently delete "${button.dataset.name}", including their attendance history? This cannot be undone.`)) {
        await api(`/api/v1/admin/users/${id}`, { method: 'DELETE' });
        forgetPhoto(Number(id));
        FT.banner($('userMessage'), 'ok', 'User and associated data deleted.');
      } else { return; }
      if (button.dataset.act === 'toggle') {
        FT.banner($('userMessage'), 'ok', button.dataset.active === 'true' ? 'User disabled.' : 'User approved.');
      }
      loadUsers(state.users);
      loadOverview();
    } catch (error) { FT.banner($('userMessage'), 'err', error.message); }
  });

  // ------------------------------------------------------- administration
  async function loadManagement() {
    $('adminAccounts').innerHTML = '<div class="loading">Loading administrator accounts…</div>';
    $('auditLogs').innerHTML = '<div class="loading">Loading audit history…</div>';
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
              <select data-admin-role="${account.id}" data-original-role="${FT.esc(account.role)}" aria-label="Role for ${FT.esc(account.email)}">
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
      $('auditLogs').innerHTML = '<div class="empty">Audit history could not be loaded.</div>';
    }
  }

  $('adminCreateForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const submit = $('adminCreateForm').querySelector('[type="submit"]');
    submit.disabled = true;
    $('adminMessage').classList.add('hidden');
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
    } finally {
      submit.disabled = false;
    }
  });

  $('adminAccounts').addEventListener('click', async (event) => {
    const roleButton = event.target.closest('button[data-admin-role-save]');
    if (roleButton) {
      const id = roleButton.dataset.adminRoleSave;
      const roleSelect = $('adminAccounts').querySelector(`[data-admin-role="${id}"]`);
      const role = roleSelect.value;
      if (role === roleSelect.dataset.originalRole) return;
      const isCurrentAdmin = Number(id) === state.admin.id;
      const message = isCurrentAdmin
        ? 'Changing your own role will end this session and require you to sign in again. Continue?'
        : 'Changing this role updates the administrator permissions and ends their current session. Continue?';
      if (!confirm(message)) return;
      roleButton.disabled = true;
      try {
        await api(`/api/v1/admin/admin-accounts/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role }),
        });
        if (isCurrentAdmin) {
          logout();
          FT.banner($('loginError'), 'warn', 'Your role changed. Sign in again to continue.');
          return;
        }
        FT.banner($('adminMessage'), 'ok', 'Administrator role updated.');
        loadManagement();
      } catch (error) {
        FT.banner($('adminMessage'), 'err', error.message);
      } finally {
        roleButton.disabled = false;
      }
      return;
    }
    const button = event.target.closest('button[data-admin-toggle]');
    if (!button) return;
    const isActive = button.dataset.active === 'true';
    const message = isActive
      ? 'Disable this administrator? They will lose access immediately, and their current sessions will be revoked.'
      : 'Enable this administrator? They will be able to sign in again.';
    if (!confirm(message)) return;
    button.disabled = true;
    try {
      await api(`/api/v1/admin/admin-accounts/${button.dataset.adminToggle}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_active: !isActive }),
      });
      FT.banner($('adminMessage'), 'ok', isActive
        ? 'Administrator account disabled.'
        : 'Administrator account enabled.');
      loadManagement();
    } catch (error) {
      FT.banner($('adminMessage'), 'err', error.message);
    } finally {
      button.disabled = false;
    }
  });

  $('passwordForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const submit = $('passwordForm').querySelector('[type="submit"]');
    submit.disabled = true;
    $('passwordMessage').classList.add('hidden');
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
    } finally {
      submit.disabled = false;
    }
  });

  // --------------------------------------------------------------- init
  if (token) {
    api('/api/v1/auth/me').then(showApp).catch((error) => {
      if (error.status !== 401) {
        FT.banner($('loginError'), 'err', `Could not restore your session: ${error.message}`);
      }
    });
  }
})();
