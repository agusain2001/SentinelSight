# Heatmap Analytics Service - Generate activity heatmaps

import numpy as np
import cv2
import os
import logging
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict
import json

from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class HeatmapData:
    """Stores heatmap accumulator for a camera."""
    camera_id: int
    width: int = 640
    height: int = 480
    accumulator: np.ndarray = None
    total_detections: int = 0
    start_time: datetime = field(default_factory=datetime.utcnow)
    
    def __post_init__(self):
        if self.accumulator is None:
            self.accumulator = np.zeros((self.height, self.width), dtype=np.float32)
    
    def add_detection(self, x: int, y: int, width: int, height: int):
        """Add a detection to the heatmap."""
        # Create a gaussian blob at detection center
        cx, cy = x + width // 2, y + height // 2
        
        # Clamp to bounds
        cx = max(0, min(self.width - 1, cx))
        cy = max(0, min(self.height - 1, cy))
        
        # Add gaussian blur around detection
        sigma = max(width, height) // 4
        if sigma < 10:
            sigma = 10
        
        # Create local patch
        patch_size = sigma * 3
        y_start = max(0, cy - patch_size)
        y_end = min(self.height, cy + patch_size)
        x_start = max(0, cx - patch_size)
        x_end = min(self.width, cx + patch_size)
        
        for py in range(y_start, y_end):
            for px in range(x_start, x_end):
                dist = np.sqrt((px - cx)**2 + (py - cy)**2)
                value = np.exp(-dist**2 / (2 * sigma**2))
                self.accumulator[py, px] += value
        
        self.total_detections += 1
    
    def get_normalized(self) -> np.ndarray:
        """Get normalized heatmap (0-255 range)."""
        if self.accumulator.max() == 0:
            return np.zeros((self.height, self.width), dtype=np.uint8)
        
        normalized = self.accumulator / self.accumulator.max()
        return (normalized * 255).astype(np.uint8)
    
    def generate_image(self, colormap: int = cv2.COLORMAP_JET) -> np.ndarray:
        """Generate a colored heatmap image."""
        normalized = self.get_normalized()
        colored = cv2.applyColorMap(normalized, colormap)
        return colored
    
    def reset(self):
        """Reset the heatmap."""
        self.accumulator = np.zeros((self.height, self.width), dtype=np.float32)
        self.total_detections = 0
        self.start_time = datetime.utcnow()


class HeatmapAnalytics:
    """
    Generates and manages activity heatmaps for cameras.
    Tracks where detections occur over time.
    """
    
    def __init__(self):
        self.heatmaps: Dict[int, HeatmapData] = {}
        self.hourly_counts: Dict[int, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        
        # Heatmap storage directory
        self.heatmaps_dir = os.path.join(str(settings.DATA_DIR), "heatmaps")
        os.makedirs(self.heatmaps_dir, exist_ok=True)
        
        logger.info("HeatmapAnalytics initialized")
    
    def ensure_heatmap(self, camera_id: int, width: int = 640, height: int = 480):
        """Ensure a heatmap exists for a camera."""
        if camera_id not in self.heatmaps:
            self.heatmaps[camera_id] = HeatmapData(
                camera_id=camera_id,
                width=width,
                height=height
            )
    
    def add_detection(self, camera_id: int, x: int, y: int, width: int, height: int,
                      frame_width: int = 640, frame_height: int = 480):
        """Add a detection to the camera's heatmap."""
        self.ensure_heatmap(camera_id, frame_width, frame_height)
        self.heatmaps[camera_id].add_detection(x, y, width, height)
        
        # Track hourly counts
        hour_key = datetime.utcnow().strftime("%Y-%m-%d %H:00")
        self.hourly_counts[camera_id][hour_key] += 1
    
    def get_heatmap_image(self, camera_id: int, colormap: int = cv2.COLORMAP_JET) -> Optional[np.ndarray]:
        """Get the heatmap image for a camera."""
        if camera_id not in self.heatmaps:
            return None
        return self.heatmaps[camera_id].generate_image(colormap)
    
    def get_heatmap_overlay(self, camera_id: int, frame: np.ndarray, 
                            alpha: float = 0.5) -> np.ndarray:
        """Overlay heatmap on a camera frame."""
        if camera_id not in self.heatmaps:
            return frame
        
        heatmap = self.heatmaps[camera_id]
        
        # Resize heatmap to frame size if needed
        if frame.shape[:2] != (heatmap.height, heatmap.width):
            heatmap_img = cv2.resize(
                heatmap.generate_image(),
                (frame.shape[1], frame.shape[0])
            )
        else:
            heatmap_img = heatmap.generate_image()
        
        # Blend with original frame
        overlay = cv2.addWeighted(frame, 1 - alpha, heatmap_img, alpha, 0)
        return overlay
    
    def save_heatmap(self, camera_id: int) -> Optional[str]:
        """Save heatmap image to disk."""
        if camera_id not in self.heatmaps:
            return None
        
        heatmap = self.heatmaps[camera_id]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"heatmap_{camera_id}_{timestamp}.png"
        filepath = os.path.join(self.heatmaps_dir, filename)
        
        img = heatmap.generate_image()
        cv2.imwrite(filepath, img)
        
        logger.info(f"Heatmap saved: {filepath}")
        return filepath
    
    def get_stats(self, camera_id: int) -> dict:
        """Get heatmap statistics for a camera."""
        if camera_id not in self.heatmaps:
            return {"error": "No heatmap data"}
        
        heatmap = self.heatmaps[camera_id]
        
        return {
            "camera_id": camera_id,
            "total_detections": heatmap.total_detections,
            "start_time": heatmap.start_time.isoformat(),
            "duration_hours": (datetime.utcnow() - heatmap.start_time).total_seconds() / 3600,
            "hourly_counts": dict(self.hourly_counts[camera_id])
        }
    
    def get_trend_data(self, camera_id: int, hours: int = 24) -> List[dict]:
        """Get hourly trend data for a camera."""
        if camera_id not in self.hourly_counts:
            return []
        
        # Generate all hour slots
        now = datetime.utcnow()
        slots = []
        for i in range(hours, -1, -1):
            hour = now - timedelta(hours=i)
            key = hour.strftime("%Y-%m-%d %H:00")
            slots.append({
                "hour": key,
                "count": self.hourly_counts[camera_id].get(key, 0)
            })
        
        return slots
    
    def reset_heatmap(self, camera_id: int):
        """Reset heatmap for a camera."""
        if camera_id in self.heatmaps:
            self.heatmaps[camera_id].reset()
            self.hourly_counts[camera_id].clear()
    
    def reset_all(self):
        """Reset all heatmaps."""
        for camera_id in self.heatmaps:
            self.heatmaps[camera_id].reset()
        self.hourly_counts.clear()


# Global heatmap analytics instance
heatmap_analytics: Optional[HeatmapAnalytics] = None


def get_heatmap_analytics() -> HeatmapAnalytics:
    """Get or create the global heatmap analytics."""
    global heatmap_analytics
    if heatmap_analytics is None:
        heatmap_analytics = HeatmapAnalytics()
    return heatmap_analytics
