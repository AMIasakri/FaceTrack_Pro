// FaceTrack Pro - Login with Liveness + Recognition + Attendance

const video = document.getElementById('video');
const canvas = document.getElementById('canvas');
const meshCanvas = document.getElementById('mesh-canvas');
const meshCtx = meshCanvas.getContext('2d');
const resultDiv = document.getElementById('result');
const statusDiv = document.getElementById('status');

let ws = null;
let frameInterval = null;
let recognitionHandled = false;

async function startCamera() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: { width: 640, height: 480 }
        });
        video.srcObject = stream;
        showStatus('📷 Camera ready. Connecting...', 'info');
        connectWebSocket();
    } catch (err) {
        showStatus('❌ Could not access camera: ' + err.message, 'error');
    }
}

function connectWebSocket() {
    ws = new WebSocket('ws://127.0.0.1:8000/ws/recognize');

    ws.onopen = () => {
        showStatus('✅ Connected. Complete liveness checklist.', 'success');
        startSendingFrames();
    };

    ws.onmessage = (event) => {
        const result = JSON.parse(event.data);
        updateChecklist(result);
        drawMesh(result.landmarks, result.connections);
        handleRecognition(result);
    };

    ws.onerror = () => {
        showStatus('❌ WebSocket error.', 'error');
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

function drawMesh(landmarks, connections) {
    if (!landmarks || landmarks.length === 0) {
        meshCtx.clearRect(0, 0, meshCanvas.width, meshCanvas.height);
        return;
    }
    if (meshCanvas.width !== video.videoWidth || meshCanvas.height !== video.videoHeight) {
        meshCanvas.width = video.videoWidth;
        meshCanvas.height = video.videoHeight;
    }
    meshCtx.clearRect(0, 0, meshCanvas.width, meshCanvas.height);
    const w = meshCanvas.width, h = meshCanvas.height;

    if (connections && connections.length > 0) {
        meshCtx.strokeStyle = 'rgba(0, 255, 0, 0.35)';
        meshCtx.lineWidth = 1;
        meshCtx.beginPath();
        for (const [i, j] of connections) {
            if (i < landmarks.length && j < landmarks.length) {
                const [x1, y1] = landmarks[i];
                const [x2, y2] = landmarks[j];
                meshCtx.moveTo(x1 * w, y1 * h);
                meshCtx.lineTo(x2 * w, y2 * h);
            }
        }
        meshCtx.stroke();
    }

    meshCtx.fillStyle = 'rgba(255, 255, 0, 0.8)';
    for (const [x, y] of landmarks) {
        meshCtx.beginPath();
        meshCtx.arc(x * w, y * h, 1.2, 0, 2 * Math.PI);
        meshCtx.fill();
    }
}

function updateChecklist(result) {
    if (!result.face_detected) {
        showStatus('⏳ No face detected.', 'info');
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
}

async function handleRecognition(result) {
    if (!result.recognition_done || recognitionHandled) return;
    recognitionHandled = true;

    if (result.recognized && result.user) {
        const u = result.user;
        resultDiv.className = 'result success';
        resultDiv.innerHTML = `
            ✅ Welcome, ${u.name}!
            <div class="user-info">
                Similarity: ${(result.similarity * 100).toFixed(2)}%<br>
                ${u.employee_id ? 'Employee ID: ' + u.employee_id : ''}
            </div>
        `;
        resultDiv.classList.remove('hidden');
        showStatus('✅ Recognition successful!', 'success');

        // Close WebSocket after recognition
        if (ws) ws.close();

        // Record attendance
        try {
            const resp = await fetch('http://127.0.0.1:8000/api/v1/attendance/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    user_id: u.id,
                    similarity: result.similarity,
                    check_type: 'check_in',
                }),
            });
            const data = await resp.json();
            if (data.success) {
                const att = data.attendance;
                resultDiv.innerHTML += `
                    <div class="user-info" style="margin-top:10px;">
                        🕐 Check-in recorded at ${new Date(att.timestamp).toLocaleString()}
                    </div>
                `;
                showStatus('✅ Attendance recorded!', 'success');
            } else {
                resultDiv.innerHTML += `
                    <div class="user-info" style="margin-top:10px;">
                        ⚠️ ${data.message}
                    </div>
                `;
            }
        } catch (err) {
            console.error('Attendance error:', err);
            resultDiv.innerHTML += `
                <div class="user-info" style="margin-top:10px;color:#dc3545;">
                    ❌ Attendance failed: ${err.message}
                </div>
            `;
        }
    } else {
        resultDiv.className = 'result error';
        resultDiv.innerHTML = `
            ❌ Unknown face
            <div class="user-info">
                Best similarity: ${(result.similarity * 100).toFixed(2)}%
            </div>
        `;
        resultDiv.classList.remove('hidden');
        showStatus('❌ Face not recognized. Please sign up first.', 'error');
    }
}

function showStatus(message, type) {
    statusDiv.textContent = message;
    statusDiv.className = `status ${type}`;
    statusDiv.classList.remove('hidden');
}

startCamera();