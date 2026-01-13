# SentinelSight Research & Best Practices Notes

## Executive Summary

This document outlines the research conducted on leading video analytics platforms to inform the design of SentinelSight. We studied four major platforms: Milestone XProtect, BriefCam, Avigilon, and Frigate. Key features were adopted based on relevance to our MVP scope and 2-day timeline.

---

## Platforms Studied

### 1. Milestone XProtect (VMS Leader)

**Overview**: Enterprise-grade Video Management System (VMS) used by large organizations for centralized camera management across multiple sites.

**Key Features Studied**:
- Multi-site hierarchical organization (Site → Building → Floor → Camera)
- Role-based access control with granular permissions
- Camera onboarding wizard with auto-discovery
- Rule-based event triggers with complex logic
- Integration APIs for third-party analytics

**Features Adopted**:
- ✅ **Camera abstraction model** - Each camera as a discrete entity with metadata (name, location, status)
- ✅ **Status tracking** - Real-time camera health monitoring (online/offline/error)
- ⏳ **Multi-site tags** - Planned for future (location field enables basic grouping)

**Not Implemented (Future)**:
- ONVIF device discovery
- Hierarchical site structure
- User role management

---

### 2. BriefCam (Analytics Modules)

**Overview**: Video analytics platform known for its "Review, Respond, Research" methodology for post-incident and real-time analysis.

**Key Features Studied**:
- **Review Module**: Fast video synopsis for incident investigation
- **Respond Module**: Real-time alerts and notifications
- **Research Module**: Long-term analytics, heatmaps, people counting
- Attribute-based filtering (clothing color, object type, direction)
- Video synopsis (compress hours into minutes)

**Features Adopted**:
- ✅ **Review concept** - Event filtering by camera, time, rule type for post-incident search
- ✅ **Respond concept** - Real-time event feed with intrusion/loitering alerts
- ✅ **Event snapshots** - Capture frame at event moment for quick review
- ⏳ **Research concept** - Event statistics endpoint provides basic trend data

**Not Implemented (Future)**:
- Video synopsis generation
- Attribute-based search (clothing color, etc.)
- Heatmap visualization
- People counting

---

### 3. Avigilon (AI-Driven Operations)

**Overview**: Focus on reducing operator workload through AI-prioritized alerts and accelerated review workflows.

**Key Features Studied**:
- **Unusual Activity Detection (UAD)** - AI learns "normal" and flags anomalies
- **Attention-based UI** - Highlights most important alerts first
- Appearance search across cameras
- Timeline scrubbing with event markers
- GPU-accelerated inference at edge

**Features Adopted**:
- ✅ **Confidence scoring** - Each detection has confidence level for prioritization
- ✅ **Event feed sorting** - Most recent events shown first for quick attention
- ✅ **Bounding box visualization** - Clear indication of what triggered the alert
- ✅ **Quick event details** - Modal view with snapshot and metadata

**Not Implemented (Future)**:
- Unusual activity detection (requires baseline learning)
- Cross-camera appearance search
- Timeline scrubbing interface
- Edge inference optimization

---

### 4. Frigate (Local-First, Open Source)

**Overview**: Home-assistant focused NVR with emphasis on privacy, local processing, and efficient resource usage.

**Key Features Studied**:
- **Local-first processing** - No cloud dependency
- YAML/JSON configuration for cameras and zones
- MQTT event publishing for Home Assistant integration
- Zone-based detection with masks
- Clip recording (pre/post event buffer)
- Hardware acceleration (Coral TPU, OpenVINO)

**Features Adopted**:
- ✅ **Local processing** - All inference runs locally, no cloud APIs
- ✅ **Zone-based detection** - Polygon zones with configurable rules
- ✅ **JSON configuration** - Zone coordinates defined in JSON format
- ✅ **Event snapshots** - JPEG capture at event moment
- ⏳ **Config-driven approach** - Settings in Python config (not YAML yet)

**Not Implemented (Future)**:
- MQTT publishing
- Video clip recording
- YAML configuration
- Hardware acceleration support

---

## Feature Comparison Matrix

| Feature | Milestone | BriefCam | Avigilon | Frigate | SentinelSight |
|---------|-----------|----------|----------|---------|---------------|
| Multi-camera | ✅ | ✅ | ✅ | ✅ | ✅ |
| RTSP support | ✅ | ✅ | ✅ | ✅ | ✅ |
| Object detection | ✅ | ✅ | ✅ | ✅ | ✅ |
| Zone detection | ✅ | ✅ | ✅ | ✅ | ✅ |
| Intrusion alerts | ✅ | ✅ | ✅ | ✅ | ✅ |
| Loitering alerts | ✅ | ✅ | ✅ | ✅ | ✅ |
| Event filtering | ✅ | ✅ | ✅ | ✅ | ✅ |
| REST API | ✅ | ✅ | ✅ | ✅ | ✅ |
| Web dashboard | ✅ | ✅ | ✅ | ✅ | ✅ |
| Video recording | ✅ | ✅ | ✅ | ✅ | ❌ |
| RBAC | ✅ | ✅ | ✅ | ❌ | ❌ |
| MQTT/Webhooks | ❌ | ✅ | ✅ | ✅ | ❌ |
| Heatmaps | ❌ | ✅ | ✅ | ❌ | ❌ |
| Cloud integration | ✅ | ✅ | ✅ | ❌ | ❌ |

---

## Architecture Decisions

### Why FastAPI?
- **Async support**: Essential for handling multiple camera streams
- **Auto-documentation**: OpenAPI/Swagger built-in
- **Modern Python**: Type hints, Pydantic validation
- **Performance**: Comparable to Node.js/Go for I/O bound tasks

### Why YOLOv8?
- **Accuracy**: State-of-the-art detection performance
- **Speed**: Runs at 30+ FPS on modern GPUs
- **Ease of use**: Simple Ultralytics API
- **Active development**: Regular updates and improvements

### Why SQLite (MVP)?
- **Zero configuration**: No database server needed
- **Portable**: Single file database
- **Sufficient**: Handles dozens of events per minute
- **Upgradable**: Easy migration path to PostgreSQL

### Why Vanilla JavaScript?
- **No build step**: Faster iteration during 2-day sprint
- **Simpler deployment**: Just serve static files
- **Sufficient complexity**: Dashboard doesn't need React overhead

---

## Future Feature Priorities

### Priority 1 (Next 2 weeks)
1. **MQTT/Webhook publishing** - Enable integration with external systems
2. **PostgreSQL support** - Better concurrency and scaling
3. **Basic authentication** - API key or JWT-based

### Priority 2 (Next month)
4. **Video clip recording** - Capture 10s pre/post event
5. **Heatmap visualization** - Show activity density over time
6. **YAML configuration** - More user-friendly than code changes

### Priority 3 (Future)
7. **OpenVINO/TensorRT** - Hardware-accelerated inference
8. **Cross-camera tracking** - Re-identify objects across views
9. **Kubernetes deployment** - Horizontal scaling
10. **Multi-tenant RBAC** - Enterprise-ready access control

---

## Lessons Learned

### What Worked Well
- **Modular architecture** - Easy to extend and test services independently
- **Database abstraction** - SQLAlchemy makes future DB migration easy
- **Simple UI** - Vanilla JS faster for MVP than setting up React/Vue

### Challenges Faced
- **RTSP reliability** - Network cameras can be flaky; auto-reconnect is essential
- **Thread safety** - Frame buffers need careful locking
- **Zone coordinate system** - Need to clarify pixel vs normalized coordinates

### Recommendations for Production
1. Add comprehensive logging with structured output (JSON)
2. Implement circuit breakers for camera connections
3. Use message queue (Redis) for event processing
4. Add Prometheus metrics for monitoring
5. Implement proper secrets management
