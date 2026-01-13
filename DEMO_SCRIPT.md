# SentinelSight Demo Script (3-5 minutes)

## Setup Before Demo
1. Ensure backend is running: `uvicorn backend.main:app --reload`
2. Have a video file ready (or RTSP camera URL)
3. Open http://localhost:8000 in browser

---

## Demo Walkthrough

### 1. System Overview (30 seconds)
- Point out the **modern dark theme dashboard**
- Show the 4 **status cards** at top (Cameras Online, Events Today, Intrusions, Avg FPS)
- Explain the **navigation tabs**: Dashboard, Cameras, Events, Zones

### 2. Add a Camera (1 minute)
- Click **"+ Add Camera"** button
- Fill in:
  - Name: "Front Entrance"
  - Location: "Building A - Main Lobby"
  - RTSP URL: `path/to/test_video.mp4` (or real RTSP)
  - FPS: 10
- Click **Add Camera**
- Show camera appearing in grid with **status badge** (connecting → online)
- Point out the **live frame preview** updating

### 3. Configure a Zone (1 minute)
- Go to **Zones** tab
- Select the camera from dropdown
- Enter zone details:
  - Name: "Restricted Area"
  - Rule: "Intrusion Detection"
  - Color: Red (#ff0000)
  - Coordinates: `[[100, 100], [400, 100], [400, 300], [100, 300]]`
- Click **Save Zone**
- Explain: "Now any person entering this zone will trigger an alert"

### 4. View Events (1 minute)
- Return to **Dashboard**
- Wait for events to appear in the **event feed** (or explain they would appear)
- Click on an event to show the **detail modal**:
  - Event snapshot with bounding boxes
  - Timestamp, confidence, zone name
  - Object type (person/vehicle)
- Go to **Events** tab to show full event grid
- Demonstrate **filters**: camera, rule type, time range

### 5. API & Health (30 seconds)
- Open **/docs** to show **OpenAPI documentation**
- Highlight key endpoints:
  - POST /cameras - Add cameras
  - GET /events - Filtered event search
  - GET /health - System status
- Show **/api/health** response in browser

### 6. Closing Points (30 seconds)
- **What's working**: Multi-camera ingestion, YOLOv8 detection, zone rules, event storage
- **Architecture**: Modular services (ingestion, detection, rules, API)
- **What's next**: MQTT integration, video clips, authentication

---

## Key Demo Talking Points

1. **End-to-end system**: Camera → Detection → Rules → Events → Dashboard
2. **Real-time processing**: Live frames, auto-updating event feed
3. **Scalable design**: Can add 4+ cameras, modular services
4. **Production patterns**: Auto-reconnect, error handling, buffering
5. **Research-based**: Features inspired by Milestone, BriefCam, Avigilon, Frigate

---

## Troubleshooting

**Camera shows "offline":**
- Check RTSP URL is correct
- Video file path must be absolute
- Check console for error messages

**No events appearing:**
- Ensure zone is configured
- Verify zone coordinates are within frame dimensions
- Check if objects (people/vehicles) are being detected

**Slow performance:**
- Reduce max_fps setting
- Use YOLOv8n (nano) model for speed
- Reduce number of active cameras
