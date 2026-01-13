# Object detection service using YOLOv8

import cv2
import numpy as np
import logging
import time
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
import os

from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class Detection:
    """Represents a single object detection."""
    class_id: int
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x, y, width, height
    center: Tuple[int, int]  # center point
    
    def to_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "class_name": self.class_name,
            "confidence": self.confidence,
            "x": self.bbox[0],
            "y": self.bbox[1],
            "width": self.bbox[2],
            "height": self.bbox[3],
            "center_x": self.center[0],
            "center_y": self.center[1]
        }


class ObjectDetector:
    """YOLOv8-based object detector for people and vehicles."""
    
    # COCO class names we care about
    CLASS_NAMES = {
        0: "person",
        1: "bicycle",
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck"
    }
    
    def __init__(self, model_path: str = None, confidence_threshold: float = None):
        """
        Initialize the detector.
        
        Args:
            model_path: Path to YOLO model weights
            confidence_threshold: Minimum confidence for detections
        """
        self.model = None
        self.model_path = model_path or settings.DETECTION_MODEL
        self.confidence_threshold = confidence_threshold or settings.DETECTION_CONFIDENCE
        self.target_classes = settings.DETECTION_CLASSES
        
        # Performance tracking
        self.inference_times = []
        self.max_times_tracked = 100
        
        self._load_model()
    
    def _load_model(self):
        """Load the YOLOv8 model."""
        try:
            from ultralytics import YOLO
            
            logger.info(f"Loading YOLO model: {self.model_path}")
            self.model = YOLO(self.model_path)
            
            # Warm up the model
            dummy = np.zeros((640, 640, 3), dtype=np.uint8)
            self.model(dummy, verbose=False)
            
            logger.info("YOLO model loaded successfully")
            
        except ImportError:
            logger.error("ultralytics package not installed. Run: pip install ultralytics")
            raise
        except Exception as e:
            logger.error(f"Failed to load YOLO model: {e}")
            raise
    
    def detect(self, frame: np.ndarray) -> List[Detection]:
        """
        Run object detection on a frame.
        
        Args:
            frame: BGR image from OpenCV
        
        Returns:
            List of Detection objects
        """
        if self.model is None:
            logger.warning("Model not loaded")
            return []
        
        start_time = time.time()
        
        try:
            # Run inference
            results = self.model(
                frame, 
                verbose=False,
                conf=self.confidence_threshold,
                classes=self.target_classes
            )
            
            detections = []
            
            for result in results:
                boxes = result.boxes
                if boxes is None:
                    continue
                
                for box in boxes:
                    # Get box coordinates
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    x, y, w, h = int(x1), int(y1), int(x2 - x1), int(y2 - y1)
                    
                    # Get class and confidence
                    class_id = int(box.cls[0])
                    confidence = float(box.conf[0])
                    class_name = self.CLASS_NAMES.get(class_id, "unknown")
                    
                    # Calculate center point
                    center = (x + w // 2, y + h // 2)
                    
                    detections.append(Detection(
                        class_id=class_id,
                        class_name=class_name,
                        confidence=confidence,
                        bbox=(x, y, w, h),
                        center=center
                    ))
            
            # Track inference time
            inference_time = (time.time() - start_time) * 1000  # ms
            self.inference_times.append(inference_time)
            if len(self.inference_times) > self.max_times_tracked:
                self.inference_times.pop(0)
            
            return detections
            
        except Exception as e:
            logger.error(f"Detection error: {e}")
            return []
    
    def get_avg_inference_time(self) -> float:
        """Get average inference time in milliseconds."""
        if not self.inference_times:
            return 0.0
        return sum(self.inference_times) / len(self.inference_times)
    
    def draw_detections(self, frame: np.ndarray, detections: List[Detection]) -> np.ndarray:
        """
        Draw detection boxes on frame.
        
        Args:
            frame: Original frame
            detections: List of detections
        
        Returns:
            Frame with drawn boxes
        """
        output = frame.copy()
        
        for det in detections:
            x, y, w, h = det.bbox
            color = (0, 255, 0) if det.class_name == "person" else (255, 0, 0)
            
            # Draw box
            cv2.rectangle(output, (x, y), (x + w, y + h), color, 2)
            
            # Draw label
            label = f"{det.class_name}: {det.confidence:.2f}"
            label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(output, (x, y - label_size[1] - 5), (x + label_size[0], y), color, -1)
            cv2.putText(output, label, (x, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        return output


# Global detector instance (lazy loaded)
detector: Optional[ObjectDetector] = None


def get_detector() -> ObjectDetector:
    """Get or create the global detector instance."""
    global detector
    if detector is None:
        detector = ObjectDetector()
    return detector
