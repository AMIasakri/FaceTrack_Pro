/* FaceTrack Pro - registration page: liveness first, then profile details */
(() => {
  const $ = (id) => document.getElementById(id);
  const camera = $('camera'), instruction = $('instruction'), verifyBanner = $('verifyBanner');
  const banner = $('banner'), checklist = $('checklist'), form = $('form');
  let token = null;
  let verified = false;

  const client = new LivenessClient({
    video: $('video'),
    overlay: $('overlay'),
    path: '/ws/liveness',
    onState(state) {
      instruction.classList.remove('hidden');
      instruction.textContent = state.instruction;
      renderChecklist(checklist, state);
    },
    onResult(result) {
      if (result.status === 'retry') {
        FT.banner(verifyBanner, 'warn', result.message + ' A new challenge was started.');
        return;
      }
      if (result.status === 'passed') {
        verified = true;
        token = result.token;
        camera.classList.add('ok');
        FT.banner(verifyBanner, 'ok', result.message);
        setFormEnabled(true);
        client.stopCamera();
        instruction.classList.add('hidden');
        $('name').focus();
      } else {
        camera.classList.add('bad');
        FT.banner(verifyBanner, 'err', result.message);
        $('start').disabled = false;
      }
    },
    onError(message) { FT.banner(verifyBanner, 'err', message); },
    onClose() { if (!verified) { instruction.classList.add('hidden'); $('start').disabled = false; } },
  });

  function setFormEnabled(enabled) {
    ['name', 'email', 'employee', 'submit'].forEach((id) => { $(id).disabled = !enabled; });
  }

  $('start').addEventListener('click', async () => {
    verified = false; token = null;
    setFormEnabled(false);
    camera.classList.remove('ok', 'bad');
    verifyBanner.classList.add('hidden');
    $('start').disabled = true;
    try {
      await client.startCamera();
      $('placeholder').classList.add('hidden');
      client.connect();
    } catch (error) {
      FT.banner(verifyBanner, 'err', error.message);
      $('start').disabled = false;
    }
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!token) return;
    $('submit').disabled = true;
    try {
      const data = await FT.json('/api/v1/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: $('name').value,
          email: $('email').value.trim() || null,
          employee_id: $('employee').value.trim() || null,
          token,
        }),
      });
      FT.banner(banner, 'ok', data.message);
      setFormEnabled(false);
      token = null;
    } catch (error) {
      FT.banner(banner, 'err', error.message);
      $('submit').disabled = false;
      if (error.status === 400 || (error.status === 409 && /face/i.test(error.message))) {
        setFormEnabled(false);  // token expired / face already registered: verify again
        $('start').disabled = false;
      }
    }
  });
  window.addEventListener('beforeunload', () => client.stopCamera());
})();
