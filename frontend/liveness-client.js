/* FaceTrack Pro - camera + liveness WebSocket client (shared by check-in and signup pages) */
class LivenessClient {
  /**
   * @param {object} o
   * @param {HTMLVideoElement} o.video
   * @param {HTMLCanvasElement} o.overlay  face contours are drawn here
   * @param {string} o.path                WebSocket path, e.g. "/ws/recognize?check_type=check_in"
   * @param {(state: object) => void} o.onState
   * @param {(result: object) => void} o.onResult
   * @param {(message: string) => void} o.onError
   * @param {() => void} [o.onClose]
   */
  constructor(o) {
    Object.assign(this, o);
    this.stream = null;
    this.ws = null;
    this.connections = [];
    this.waiting = false;
    this.timer = null;
    this.capture = document.createElement('canvas');
  }

  async startCamera() {
    if (this.stream) return;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      });
    } catch {
      throw new Error('Camera access was denied or no camera was found. (Camera needs https:// or localhost.)');
    }
    this.video.srcObject = this.stream;
    await this.video.play();
  }

  connect() {
    this.disconnect();
    this.ws = new WebSocket(FT.wsUrl(this.path));
    this.ws.onopen = () => this._loop();
    this.ws.onmessage = (event) => this._message(JSON.parse(event.data));
    this.ws.onerror = () => this.onError('Connection error. Is the server running?');
    this.ws.onclose = () => { this._stopLoop(); this.clearOverlay(); if (this.onClose) this.onClose(); };
  }

  _message(msg) {
    this.waiting = false;
    if (msg.type === 'hello') this.connections = msg.connections;
    else if (msg.type === 'state') { this.drawMesh(msg.landmarks); this.onState(msg); }
    else if (msg.type === 'result') this.onResult(msg);
    else if (msg.type === 'error') this.onError(msg.message);
  }

  /** Send the next frame only after the previous one was answered (no queue build-up). */
  _loop() {
    this._stopLoop();
    this.timer = setInterval(() => {
      if (this.waiting || !this.ws || this.ws.readyState !== WebSocket.OPEN || !this.video.videoWidth) return;
      this.capture.width = this.video.videoWidth;
      this.capture.height = this.video.videoHeight;
      this.capture.getContext('2d').drawImage(this.video, 0, 0);
      this.waiting = true;
      this.ws.send(JSON.stringify({ frame: this.capture.toDataURL('image/jpeg', 0.7) }));
    }, 100);
  }

  _stopLoop() { if (this.timer) { clearInterval(this.timer); this.timer = null; } this.waiting = false; }

  clearOverlay() {
    const ctx = this.overlay.getContext('2d');
    ctx.clearRect(0, 0, this.overlay.width, this.overlay.height);
  }

  drawMesh(points) {
    const canvas = this.overlay;
    canvas.width = this.video.videoWidth || 640;
    canvas.height = this.video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!points || !points.length) return;
    ctx.strokeStyle = 'rgba(124, 255, 178, 0.85)';
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    for (const [a, b] of this.connections) {
      if (!points[a] || !points[b]) continue;
      ctx.moveTo(points[a][0] * canvas.width, points[a][1] * canvas.height);
      ctx.lineTo(points[b][0] * canvas.width, points[b][1] * canvas.height);
    }
    ctx.stroke();
  }

  disconnect() {
    this._stopLoop();
    if (this.ws) { this.ws.onclose = null; this.ws.close(); this.ws = null; }
    this.clearOverlay();
  }

  stopCamera() {
    this.disconnect();
    if (this.stream) { this.stream.getTracks().forEach((t) => t.stop()); this.stream = null; }
    this.video.srcObject = null;
  }
}

/** Update the three checklist rows from a "state" message. */
function renderChecklist(root, state) {
  const flags = {
    blink: state.blink_detected,
    turn: state.head_movement_detected,
    texture: state.texture_detected,
  };
  for (const [key, done] of Object.entries(flags)) {
    const item = root.querySelector(`[data-check="${key}"]`);
    item.classList.toggle('done', !!done);
    item.querySelector('.mark').textContent = done ? '✓' : '';
  }
  const turn = root.querySelector('[data-check="turn"] .label');
  turn.textContent = state.challenge === 'left' || state.challenge === 'right'
    ? `Turn your head to the ${state.challenge}` : 'Turn your head';
  root.nextElementSibling.textContent =
    `eye ratio ${state.ear_avg} · head ${state.yaw} · sharpness ${state.texture_score}`;
}
