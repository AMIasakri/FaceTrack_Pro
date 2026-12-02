/* FaceTrack Pro - check-in / check-out kiosk page */
(() => {
  const $ = (id) => document.getElementById(id);
  const camera = $('camera'), instruction = $('instruction'), banner = $('banner');
  const result = $('result'), again = $('again'), checklist = $('checklist');
  let checkType = 'check_in';
  let finished = false;

  const client = new LivenessClient({
    video: $('video'),
    overlay: $('overlay'),
    path: '',
    onState(state) {
      instruction.classList.remove('hidden');
      instruction.textContent = state.instruction;
      renderChecklist(checklist, state);
    },
    onResult: showResult,
    onError(message) { FT.banner(banner, 'err', message); },
    onClose() {
      instruction.classList.add('hidden');
      if (!finished) { $('start').disabled = false; }
    },
  });

  function reset() {
    finished = false;
    camera.classList.remove('ok', 'bad');
    result.classList.add('hidden');
    banner.classList.add('hidden');
    again.classList.add('hidden');
    checklist.querySelectorAll('li').forEach((li) => { li.classList.remove('done'); li.querySelector('.mark').textContent = ''; });
  }

  function showResult(r) {
    if (r.status === 'retry') {
      FT.banner(banner, 'warn', r.message + ' A new challenge was started.');
      camera.classList.add('bad');
      setTimeout(() => camera.classList.remove('bad'), 1500);
      return;
    }
    finished = true;
    banner.classList.add('hidden');
    result.classList.remove('hidden');
    again.classList.remove('hidden');
    const ok = r.status === 'success';
    camera.classList.add(ok || r.status === 'duplicate' ? 'ok' : 'bad');
    if (r.user) {
      const att = r.attendance;
      const icon = ok ? '✅' : 'ℹ️';
      result.innerHTML = `
        <div class="big">${icon}</div>
        <h3>${FT.esc(r.user.name)}</h3>
        <div class="muted">${FT.esc(r.user.employee_id || '')}</div>
        <p>${FT.esc(r.message)}</p>
        <div class="muted">${att ? FT.esc(FT.time(att.timestamp)) : ''} · match ${(r.similarity * 100).toFixed(1)}%</div>`;
    } else {
      const icon = r.status === 'pending' ? '⏳' : '⚠️';
      result.innerHTML = `<div class="big">${icon}</div><p>${FT.esc(r.message)}</p>`;
    }
  }

  async function begin() {
    reset();
    $('start').disabled = true;
    $('stop').disabled = false;
    try {
      await client.startCamera();
      $('placeholder').classList.add('hidden');
      client.path = `/ws/recognize?check_type=${checkType}`;
      client.connect();
    } catch (error) {
      FT.banner(banner, 'err', error.message);
      $('start').disabled = false;
      $('stop').disabled = true;
    }
  }

  $('start').addEventListener('click', begin);
  again.addEventListener('click', begin);
  $('stop').addEventListener('click', () => {
    client.stopCamera();
    reset();
    $('placeholder').classList.remove('hidden');
    instruction.classList.add('hidden');
    $('start').disabled = false;
    $('stop').disabled = true;
  });
  $('mode').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-type]');
    if (!button) return;
    checkType = button.dataset.type;
    document.querySelectorAll('#mode button').forEach((b) => b.classList.toggle('active', b === button));
    if (client.ws) begin();  // restart the session with the new action
  });
  window.addEventListener('beforeunload', () => client.stopCamera());
})();
