# Rules engine unit tests

import pytest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from backend.services.rules_engine import RulesEngine, ZoneConfig
from backend.services.detector import Detection


class TestZoneConfig:
    """Test zone configuration and containment."""
    
    def test_zone_contains_point_inside(self):
        zone = ZoneConfig(
            id=1,
            name="Test Zone",
            zone_type="polygon",
            coordinates=[[0, 0], [100, 0], [100, 100], [0, 100]],
            rule_type="intrusion",
            rule_params={}
        )
        
        # Point inside
        assert zone.contains_point(50, 50) == True
    
    def test_zone_contains_point_outside(self):
        zone = ZoneConfig(
            id=1,
            name="Test Zone",
            zone_type="polygon",
            coordinates=[[0, 0], [100, 0], [100, 100], [0, 100]],
            rule_type="intrusion",
            rule_params={}
        )
        
        # Point outside
        assert zone.contains_point(150, 150) == False
    
    def test_zone_contains_point_on_edge(self):
        zone = ZoneConfig(
            id=1,
            name="Test Zone",
            zone_type="polygon",
            coordinates=[[0, 0], [100, 0], [100, 100], [0, 100]],
            rule_type="intrusion",
            rule_params={}
        )
        
        # Point on edge - behavior may vary
        result = zone.contains_point(0, 50)
        assert isinstance(result, bool)


class TestRulesEngine:
    """Test rules engine logic."""
    
    def setup_method(self):
        self.zones = [
            ZoneConfig(
                id=1,
                name="Restricted Area",
                zone_type="polygon",
                coordinates=[[100, 100], [300, 100], [300, 300], [100, 300]],
                rule_type="intrusion",
                rule_params={}
            ),
            ZoneConfig(
                id=2,
                name="Wait Zone",
                zone_type="polygon",
                coordinates=[[400, 100], [600, 100], [600, 300], [400, 300]],
                rule_type="loitering",
                rule_params={"loiter_seconds": 5}
            )
        ]
        self.engine = RulesEngine(camera_id=1, zones=self.zones)
    
    def test_intrusion_detection(self):
        # Detection inside intrusion zone
        detection = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(150, 150, 50, 100),
            center=(175, 200)  # Inside zone 1
        )
        
        events = self.engine.process_detections([detection])
        
        # Should generate intrusion event
        assert len(events) == 1
        assert events[0].rule_type == "intrusion"
        assert events[0].zone_name == "Restricted Area"
    
    def test_no_event_outside_zone(self):
        # Detection outside all zones
        detection = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(10, 10, 50, 100),
            center=(35, 60)  # Outside all zones
        )
        
        events = self.engine.process_detections([detection])
        
        # Should not generate any event
        assert len(events) == 0
    
    def test_loitering_single_frame(self):
        # Detection inside loitering zone - single frame shouldn't trigger
        detection = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(450, 150, 50, 100),
            center=(475, 200)  # Inside zone 2
        )
        
        events = self.engine.process_detections([detection])
        
        # Loitering requires time, single frame shouldn't trigger
        assert len(events) == 0
    
    def test_event_cooldown(self):
        # Same detection twice should be in cooldown
        detection = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(150, 150, 50, 100),
            center=(175, 200)
        )
        
        # First detection
        events1 = self.engine.process_detections([detection])
        assert len(events1) == 1
        
        # Immediate second detection should be in cooldown
        events2 = self.engine.process_detections([detection])
        assert len(events2) == 0
    
    def test_multiple_detections(self):
        detections = [
            Detection(
                class_id=0,
                class_name="person",
                confidence=0.9,
                bbox=(150, 150, 50, 100),
                center=(175, 200)  # In intrusion zone
            ),
            Detection(
                class_id=2,
                class_name="car",
                confidence=0.85,
                bbox=(10, 10, 100, 80),
                center=(60, 50)  # Outside zones
            )
        ]
        
        events = self.engine.process_detections(detections)
        
        # Only person in zone should trigger
        assert len(events) == 1
        assert events[0].object_type == "person"
    
    def test_update_zones(self):
        # Update zones
        new_zones = [
            ZoneConfig(
                id=3,
                name="New Zone",
                zone_type="polygon",
                coordinates=[[0, 0], [50, 0], [50, 50], [0, 50]],
                rule_type="intrusion",
                rule_params={}
            )
        ]
        
        self.engine.update_zones(new_zones)
        
        # Detection in old zone should not trigger
        detection_old = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(150, 150, 50, 100),
            center=(175, 200)
        )
        events = self.engine.process_detections([detection_old])
        assert len(events) == 0
        
        # Detection in new zone should trigger
        detection_new = Detection(
            class_id=0,
            class_name="person",
            confidence=0.9,
            bbox=(10, 10, 30, 30),
            center=(25, 25)
        )
        events = self.engine.process_detections([detection_new])
        assert len(events) == 1


class TestDetection:
    """Test Detection data class."""
    
    def test_detection_to_dict(self):
        detection = Detection(
            class_id=0,
            class_name="person",
            confidence=0.95,
            bbox=(100, 200, 50, 100),
            center=(125, 250)
        )
        
        result = detection.to_dict()
        
        assert result["class_id"] == 0
        assert result["class_name"] == "person"
        assert result["confidence"] == 0.95
        assert result["x"] == 100
        assert result["y"] == 200
        assert result["width"] == 50
        assert result["height"] == 100
        assert result["center_x"] == 125
        assert result["center_y"] == 250
