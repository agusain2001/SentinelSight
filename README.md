# SentinelSight - AI Video Analytics Platform

A multi-camera video analytics platform that provides real-time object detection, zone-based intrusion/loitering alerts, and a modern web dashboard.

## 📸 Dashboard Preview

![SentinelSight Dashboard](docs/images/dashboard_full.png)

*Modern dark theme dashboard with live camera feeds, event monitoring, and real-time analytics*

## 🎯 Features

### Core Capabilities
- **Multi-Camera RTSP Ingestion** - Connect 4+ RTSP camera streams with auto-reconnect
- **AI Object Detection** - YOLOv8-powered person and vehicle detection
- **Zone-Based Rules** - Define polygon zones with specific rules:
  - **Intrusion Detection** - Alert when objects enter restricted zones
  - **Loitering Detection** - Alert when objects remain in zone beyond threshold
- **Event Management** - Persistent event storage with snapshots and filtering
- **Modern Dashboard** - Real-time camera previews, event feed, and zone editor

### ✅ Bonus Features (Implemented)
- **MQTT/Webhook Publishing** - Push events to external systems in real-time
- **Multi-Site Support** - Group cameras by region, city, building, floor
- **Heatmap Analytics** - Visualize activity density over time
- **Clip Recording** - Capture video clips around events (pre/post)
- **Role-Based Access Control** - Admin, operator, viewer roles with API keys

### Technical Highlights
- FastAPI backend with async processing
- SQLite database (easily switchable to PostgreSQL)
- Modular service architecture
- RESTful API with OpenAPI documentation
- Responsive web UI with dark theme

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- pip
- (Optional) Docker & Docker Compose

### Option 1: Local Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/sentinelsight.git
cd sentinelsight

# Create virtual environment
python -m venv venv
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Run the application
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### Option 2: Docker Compose

```bash
# Build and run
docker-compose up --build

# Or run in background
docker-compose up -d
```

### Access the Dashboard
Open http://localhost:8000 in your browser.

## 📹 Adding a Camera

### Via Dashboard
1. Click **"+ Add Camera"** button
2. Enter camera name and location
3. Enter RTSP URL: `rtsp://username:password@ip:554/stream`
4. Click **"Add Camera"**

### Via API
```bash
curl -X POST http://localhost:8000/api/cameras \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Front Entrance",
    "location": "Building A - Floor 1",
    "rtsp_url": "rtsp://user:pass@192.168.1.100:554/stream1",
    "max_fps": 10
  }'
```

### Demo Mode (No RTSP Camera)
You can use a video file instead of RTSP URL for testing:
```json
{
  "rtsp_url": "path/to/video.mp4"
}
```

## 🎯 Configuring Detection Zones

### Via Dashboard
1. Go to **Zones** tab
2. Select a camera
3. Enter zone name and rule type
4. Define coordinates as JSON array: `[[100,100], [300,100], [300,300], [100,300]]`
5. Click **Save Zone**

### Via API
```bash
curl -X POST http://localhost:8000/api/cameras/1/zones \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Restricted Area",
    "zone_type": "polygon",
    "coordinates": [[100,100], [400,100], [400,300], [100,300]],
    "rule_type": "intrusion",
    "color": "#ff0000"
  }'
```

## 📡 API Reference

### Core Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/cameras` | GET | List all cameras |
| `/api/cameras` | POST | Add new camera |
| `/api/cameras/{id}` | GET | Get camera details |
| `/api/cameras/{id}` | DELETE | Remove camera |
| `/api/cameras/{id}/frame` | GET | Get latest frame (JPEG) |
| `/api/cameras/{id}/zones` | GET/POST | Manage camera zones |
| `/api/events` | GET | List events (with filters) |
| `/api/events/{id}` | GET | Get event details |
| `/api/health` | GET | System health check |
| `/api/metrics` | GET | Performance metrics |

### Bonus Feature Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/users/register` | POST | Register new user |
| `/api/users/login` | POST | Login, get API key |
| `/api/sites` | GET/POST | Multi-site management |
| `/api/analytics/heatmaps/{id}` | GET | Get heatmap image |
| `/api/analytics/webhooks` | GET/POST | Configure webhooks |
| `/api/analytics/mqtt/configure` | POST | Configure MQTT |
| `/api/analytics/clips` | GET | List video clips |
| `/api/analytics/audit-logs` | GET | View audit logs |

Full API documentation: http://localhost:8000/docs

## 🔒 Authentication (Bonus Feature)

### User Registration
```bash
curl -X POST http://localhost:8000/api/users/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "admin",
    "email": "admin@example.com",
    "password": "securepassword",
    "role": "admin"
  }'
```

### Login & Get API Key
```bash
curl -X POST http://localhost:8000/api/users/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "securepassword"}'
```

### Using API Key
```bash
curl http://localhost:8000/api/cameras \
  -H "X-API-Key: your-api-key-here"
```

## 📊 Analytics (Bonus Features)

### Webhooks
Configure webhooks to receive events:
```bash
curl -X POST http://localhost:8000/api/analytics/webhooks \
  -H "Content-Type: application/json" \
  -d '{
    "id": "my-webhook",
    "url": "https://example.com/webhook",
    "events": ["intrusion", "loitering"]
  }'
```

### MQTT
Configure MQTT broker:
```bash
curl -X POST http://localhost:8000/api/analytics/mqtt/configure \
  -H "Content-Type: application/json" \
  -d '{
    "broker": "localhost",
    "port": 1883,
    "topic_prefix": "sentinelsight",
    "enabled": true
  }'
```

## 🧪 Testing

### Run Tests
```bash
# Install test dependencies
pip install pytest httpx

# Run all tests
pytest backend/tests/ -v

# Run with coverage
pytest --cov=backend backend/tests/
```

## 📁 Project Structure

```
sentinelsight/
├── backend/
│   ├── main.py              # FastAPI application
│   ├── config.py            # Configuration settings
│   ├── database.py          # Database setup
│   ├── schemas.py           # Pydantic models
│   ├── models/              # SQLAlchemy models
│   │   ├── camera.py
│   │   ├── event.py
│   │   ├── zone.py
│   │   └── user.py          # User, Site, AuditLog
│   ├── routes/              # API endpoints
│   │   ├── cameras.py
│   │   ├── events.py
│   │   ├── health.py
│   │   ├── users.py         # User management
│   │   ├── sites.py         # Multi-site
│   │   └── analytics.py     # Heatmaps, webhooks
│   ├── services/            # Core services
│   │   ├── ingestion.py     # RTSP stream manager
│   │   ├── detector.py      # YOLOv8 detection
│   │   ├── rules_engine.py  # Zone & rule logic
│   │   ├── pipeline.py      # Processing orchestrator
│   │   ├── publisher.py     # MQTT/Webhooks
│   │   ├── heatmap.py       # Heatmap analytics
│   │   └── clip_recorder.py # Video clips
│   └── middleware/
│       └── auth.py          # Authentication
├── frontend/
│   ├── index.html           # Dashboard HTML
│   ├── styles/main.css      # Styles
│   └── js/app.js            # Frontend logic
├── docs/
│   └── images/              # Screenshots
├── data/                    # Database & snapshots
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## 🔒 Security & Privacy Notes

### Data Minimization
- Only stores event snapshots, not continuous video
- Snapshots can be auto-deleted after retention period
- No facial recognition or biometric storage

### Access Control
- Role-based access (admin, operator, viewer)
- API key authentication
- Audit logging for all actions

## 📜 License

MIT License - See LICENSE file for details.

## 🙏 Acknowledgments

- [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics) - Object detection
- [FastAPI](https://fastapi.tiangolo.com/) - Web framework
- [OpenCV](https://opencv.org/) - Video processing
