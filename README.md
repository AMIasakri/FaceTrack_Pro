# 🎯 FaceTrack Pro

> **AI-powered face recognition attendance system with liveness detection**

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![InsightFace](https://img.shields.io/badge/InsightFace-2.1-orange)](https://github.com/deepinsight/insightface)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10.14-4285F4?logo=google&logoColor=white)](https://mediapipe.dev/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-13%20passed-brightgreen)](tests/)

---

## 📌 About

**FaceTrack Pro** is a production-ready face recognition attendance system that combines:

- 🎯 **Face Recognition** — Powered by InsightFace (ArcFace, 512-dim embeddings)
- 🛡️ **Liveness Detection** — Anti-spoofing (blink, head movement, texture analysis)
- 🌐 **Web Application** — FastAPI + modern UI
- 📊 **Admin Dashboard** — Real-time stats & attendance list
- 🐳 **Docker Ready** — Easy deployment
- ✅ **Tested** — 13 automated tests

**Built for companies** that need reliable, contactless attendance tracking.

---

## ✨ Features

### 🔐 Authentication & Signup
- Face-based signup with **liveness verification**
- Real-time face mesh overlay (MediaPipe)
- Store 512-dim face embeddings (not raw images — privacy first)

### 🎯 Recognition & Attendance
- Real-time face recognition from database
- **Liveness check before recognition** (anti-spoofing)
- Automatic attendance recording (check-in / check-out)
- Prevent duplicate check-ins within 5 minutes

### 📊 Admin Dashboard
- Real-time statistics (total users, today's attendance, weekly)
- Attendance list with similarity scores
- User management list
- Clean, responsive UI

### 🛡️ Liveness Detection
- **Eye blink detection** (EAR — Eye Aspect Ratio)
- **Head movement tracking** (nose tip displacement)
- **Texture analysis** (Laplacian variance)
- Persistent checklist (once passed, stays passed)

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | FastAPI, Uvicorn |
| **Face Recognition** | InsightFace (buffalo_sc), ONNX Runtime |
| **Liveness** | MediaPipe Face Mesh, OpenCV |
| **Database** | SQLite (Phase 1) → PostgreSQL (Phase 2) |
| **Frontend** | HTML5, CSS3, JavaScript (Vanilla) |
| **Real-time** | WebSocket |
| **Testing** | pytest, pytest-asyncio |
| **Code Quality** | Ruff, Black, MyPy |
| **Container** | Docker, Docker Compose |

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.11** (not 3.12+ — compatibility issues)
- **Webcam** (for liveness & recognition)
- **NVIDIA GPU** (optional — CPU works but slower)

### Installation

```bash
# 1. Clone
git clone https://github.com/AMIasakri/FaceTrack-Pro.git
cd FaceTrack-Pro

# 2. Virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env with your settings

# 5. Run
python -m uvicorn app.main:app --reload