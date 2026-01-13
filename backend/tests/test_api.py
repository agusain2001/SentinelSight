# API endpoint tests

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from backend.main import app
from backend.database import Base, get_db


# Test database setup
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


class TestHealthEndpoints:
    """Test health and info endpoints."""
    
    def test_api_info(self, client):
        response = client.get("/api")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "SentinelSight"
        assert "version" in data
    
    def test_health_check(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert data["database"] == "connected"


class TestCameraEndpoints:
    """Test camera CRUD endpoints."""
    
    def test_list_cameras_empty(self, client):
        response = client.get("/api/cameras")
        assert response.status_code == 200
        data = response.json()
        assert data["cameras"] == []
        assert data["total"] == 0
    
    def test_create_camera(self, client):
        camera_data = {
            "name": "Test Camera 1",
            "location": "Test Location",
            "rtsp_url": "rtsp://test:test@localhost:554/stream",
            "max_fps": 10
        }
        response = client.post("/api/cameras", json=camera_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Camera 1"
        assert data["location"] == "Test Location"
        assert data["status"] == "offline"
        assert "id" in data
    
    def test_get_camera(self, client):
        # First create a camera
        camera_data = {
            "name": "Test Camera 2",
            "rtsp_url": "rtsp://test@localhost/stream2"
        }
        create_response = client.post("/api/cameras", json=camera_data)
        camera_id = create_response.json()["id"]
        
        # Then get it
        response = client.get(f"/api/cameras/{camera_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Camera 2"
    
    def test_get_camera_not_found(self, client):
        response = client.get("/api/cameras/9999")
        assert response.status_code == 404
    
    def test_delete_camera(self, client):
        # Create camera
        camera_data = {
            "name": "To Delete",
            "rtsp_url": "rtsp://delete@localhost/stream"
        }
        create_response = client.post("/api/cameras", json=camera_data)
        camera_id = create_response.json()["id"]
        
        # Delete it
        response = client.delete(f"/api/cameras/{camera_id}")
        assert response.status_code == 204
        
        # Verify it's gone
        get_response = client.get(f"/api/cameras/{camera_id}")
        assert get_response.status_code == 404


class TestEventEndpoints:
    """Test event endpoints."""
    
    def test_list_events_empty(self, client):
        response = client.get("/api/events")
        assert response.status_code == 200
        data = response.json()
        assert data["events"] == []
        assert data["total"] == 0
    
    def test_events_filtering(self, client):
        # Test filter parameters
        response = client.get("/api/events?rule_type=intrusion&page=1&page_size=10")
        assert response.status_code == 200
        data = response.json()
        assert "events" in data
        assert "total" in data
    
    def test_events_stats(self, client):
        response = client.get("/api/events/stats/summary")
        assert response.status_code == 200
        data = response.json()
        assert "total_events" in data
        assert "by_rule_type" in data


class TestZoneEndpoints:
    """Test zone CRUD endpoints."""
    
    def test_create_zone(self, client):
        # First create a camera
        camera_data = {
            "name": "Zone Test Camera",
            "rtsp_url": "rtsp://test@localhost/zonestream"
        }
        camera_response = client.post("/api/cameras", json=camera_data)
        camera_id = camera_response.json()["id"]
        
        # Create zone
        zone_data = {
            "name": "Test Zone",
            "zone_type": "polygon",
            "coordinates": [[100, 100], [200, 100], [200, 200], [100, 200]],
            "rule_type": "intrusion",
            "rule_params": {},
            "color": "#ff0000"
        }
        response = client.post(f"/api/cameras/{camera_id}/zones", json=zone_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Zone"
        assert data["rule_type"] == "intrusion"
    
    def test_list_zones(self, client):
        # Get cameras first
        cameras_response = client.get("/api/cameras")
        cameras = cameras_response.json()["cameras"]
        
        if cameras:
            camera_id = cameras[0]["id"]
            response = client.get(f"/api/cameras/{camera_id}/zones")
            assert response.status_code == 200
            assert isinstance(response.json(), list)
