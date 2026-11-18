// FaceTrack Pro - Signup with Real Liveness (WebSocket)

const video = document.getElementById('video');
const canvas = document.getElementById('canvas');
const submitBtn = document.getElementById('submit-btn');
const statusDiv = document.getElementById('status');

let livenessPassed = false;
let ws = null;
let frameInterval = null;

async function startCamera() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: { width: 640, height: 480 }
        });
        video.srcObject = stream;
        showStatus('📷 Camera ready. Connecting to liveness server...', 'info');
        connectWebSocket();
    } catch (err) {
        showStatus('❌ Could not access camera: ' + err.message, 'error');
    }
}

function connectWebSocket() {
    ws = new WebSocket('ws://127.0.0.1:8000/ws/liveness');

    ws.onopen = () => {
        showStatus('✅ Connected. Complete the liveness checklist.', 'success');
        startSendingFrames();
    };

    ws.onmessage = (event) => {
        const result = JSON.parse(event.data);
        updateChecklist(result);
    };

    ws.onerror = () => {
        showStatus('❌ WebSocket error. Is the server running?', 'error');
    };

    ws.onclose = () => {
        if (frameInterval) clearInterval(frameInterval);
    };
}

function startSendingFrames() {
    frameInterval = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN && video.videoWidth > 0) {
            sendFrame();
        }
    }, 200);
}

function sendFrame() {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0);
    const frameData = canvas.toDataURL('image/jpeg', 0.7);
    ws.send(JSON.stringify({ frame: frameData }));
}

function updateChecklist(result) {
    if (!result.face_detected) {
        showStatus('⏳ No face detected. Please look at the camera.', 'info');
        return;
    }

    const items = [
        ['check-blink', result.blink_detected],
        ['check-head', result.head_movement_detected],
        ['check-texture', result.texture_detected],
    ];

    items.forEach(([id, passed]) => {
        const el = document.getElementById(id);
        if (passed) {
            el.classList.add('passed');
            el.querySelector('.icon').textContent = '✓';
        }
    });

    if (result.all_passed && !livenessPassed) {
        livenessPassed = true;
        submitBtn.disabled = false;
        showStatus('✅ Liveness verified! You can now sign up.', 'success');
    } else if (!livenessPassed) {
        showStatus(
            `⏳ Liveness: Blink=${result.blink_detected ? '✓' : '○'} ` +
            `Head=${result.head_movement_detected ? '✓' : '○'} ` +
            `Texture=${result.texture_detected ? '✓' : '○'}`,
            'info'
        );
    }
}

function captureImage() {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0);

    return new Promise((resolve) => {
        canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.95);
    });
}

submitBtn.addEventListener('click', async () => {
    const name = document.getElementById('name').value.trim();
    const email = document.getElementById('email').value.trim();
    const employeeId = document.getElementById('employee_id').value.trim();

    if (!name) {
        showStatus('❌ Name is required', 'error');
        return;
    }

    if (!livenessPassed) {
        showStatus('❌ Please complete liveness checklist first', 'error');
        return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = 'Processing...';
    showStatus('📤 Uploading...', 'info');

    try {
        const blob = await captureImage();

        const formData = new FormData();
        formData.append('name', name);
        if (email) formData.append('email', email);
        if (employeeId) formData.append('employee_id', employeeId);
        formData.append('image', blob, 'face.jpg');

        const response = await fetch('http://127.0.0.1:8000/api/v1/signup', {
            method: 'POST',
            body: formData,
        });

        const data = await response.json();

        if (response.ok && data.success) {
            showStatus(`✅ ${data.message}`, 'success');
            submitBtn.textContent = 'Signup Complete!';
        } else {
            showStatus(`❌ ${data.detail || 'Signup failed'}`, 'error');
            submitBtn.disabled = false;
            submitBtn.textContent = 'Complete Signup';
        }
    } catch (err) {
        showStatus(`❌ Error: ${err.message}`, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Complete Signup';
    }
});

function showStatus(message, type) {
    statusDiv.textContent = message;
    statusDiv.className = `status ${type}`;
    statusDiv.style.display = 'block';
}

startCamera();