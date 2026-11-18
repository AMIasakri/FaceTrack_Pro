// FaceTrack Pro - Admin Dashboard

const API = 'http://127.0.0.1:8000/api/v1';

async function loadData() {
    try {
        // Stats
        const stats = await fetch(`${API}/admin/stats`).then(r => r.json());
        document.getElementById('stat-users').textContent = stats.total_users;
        document.getElementById('stat-today').textContent = stats.today_attendance;
        document.getElementById('stat-week').textContent = stats.week_attendance;

        // Attendance
        const att = await fetch(`${API}/attendance?limit=50`).then(r => r.json());
        renderAttendance(att.records);

        // Users
        const users = await fetch(`${API}/admin/users`).then(r => r.json());
        renderUsers(users.users);
    } catch (err) {
        console.error('Load error:', err);
    }
}

function renderAttendance(records) {
    const container = document.getElementById('attendance-table');
    if (!records || records.length === 0) {
        container.innerHTML = '<div class="loading">No attendance records yet.</div>';
        return;
    }

    let html = `
        <table>
            <thead>
                <tr>
                    <th>ID</th>
                    <th>User</th>
                    <th>Time</th>
                    <th>Type</th>
                    <th>Similarity</th>
                </tr>
            </thead>
            <tbody>
    `;

    for (const r of records) {
        const time = new Date(r.timestamp).toLocaleString();
        const typeClass = r.check_type === 'check_in' ? 'check-in' : 'check-out';
        const typeLabel = r.check_type.replace('_', ' ');
        html += `
            <tr>
                <td>#${r.id}</td>
                <td>${r.user_name}</td>
                <td>${time}</td>
                <td><span class="badge ${typeClass}">${typeLabel}</span></td>
                <td>${(r.similarity * 100).toFixed(1)}%</td>
            </tr>
        `;
    }

    html += '</tbody></table>';
    container.innerHTML = html;
}

function renderUsers(users) {
    const container = document.getElementById('users-table');
    if (!users || users.length === 0) {
        container.innerHTML = '<div class="loading">No users yet.</div>';
        return;
    }

    let html = `
        <table>
            <thead>
                <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Email</th>
                    <th>Employee ID</th>
                    <th>Status</th>
                    <th>Created</th>
                </tr>
            </thead>
            <tbody>
    `;

    for (const u of users) {
        const statusClass = u.is_active ? 'active' : 'inactive';
        const statusLabel = u.is_active ? 'Active' : 'Inactive';
        const created = u.created_at ? new Date(u.created_at).toLocaleDateString() : '-';
        html += `
            <tr>
                <td>#${u.id}</td>
                <td>${u.name}</td>
                <td>${u.email || '-'}</td>
                <td>${u.employee_id || '-'}</td>
                <td><span class="badge ${statusClass}">${statusLabel}</span></td>
                <td>${created}</td>
            </tr>
        `;
    }

    html += '</tbody></table>';
    container.innerHTML = html;
}

function showTab(tab) {
    document.getElementById('tab-attendance').style.display = tab === 'attendance' ? 'block' : 'none';
    document.getElementById('tab-users').style.display = tab === 'users' ? 'block' : 'none';

    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    event.target.classList.add('active');
}

// Load on start
loadData();