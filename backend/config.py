# SentinelSight - AI Video Analytics Platform

from pydantic_settings import BaseSettings
from pathlib import Path
import os


class Settings(BaseSettings):
    """Application configuration settings."""
    
    # Application metadata
    APP_NAME: str = "SentinelSight"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # Server configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Database
    DATABASE_URL: str = "sqlite:///./data/sentinelsight.db"
    
    # Storage paths
    BASE_DIR: Path = Path(__file__).parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    SNAPSHOTS_DIR: Path = DATA_DIR / "snapshots"
    
    # RTSP configuration
    RTSP_TIMEOUT: int = 10  # seconds
    RTSP_RECONNECT_DELAY: int = 5  # seconds
    RTSP_MAX_RECONNECT_ATTEMPTS: int = 10
    FRAME_BUFFER_SIZE: int = 30
    
    # Detection configuration
    DETECTION_MODEL: str = "yolov8n.pt"  # nano model for speed
    DETECTION_CONFIDENCE: float = 0.5
    DETECTION_CLASSES: list = [0, 2]  # person=0, car=2 in COCO
    
    # Rules configuration
    LOITERING_THRESHOLD: int = 10  # seconds
    
    # Performance
    INFERENCE_WORKERS: int = 2
    MAX_FPS: int = 10  # limit processing FPS per camera
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

# Ensure directories exist
os.makedirs(settings.DATA_DIR, exist_ok=True)
os.makedirs(settings.SNAPSHOTS_DIR, exist_ok=True)
