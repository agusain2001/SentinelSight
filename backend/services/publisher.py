# Event Publisher Service - MQTT and Webhook integration

import logging
import json
import asyncio
import aiohttp
from typing import Optional, List, Dict, Callable
from dataclasses import dataclass, field
from datetime import datetime
import threading
import queue

logger = logging.getLogger(__name__)


@dataclass
class WebhookConfig:
    """Webhook endpoint configuration."""
    id: str
    url: str
    events: List[str] = field(default_factory=lambda: ["*"])  # ["intrusion", "loitering"] or ["*"]
    headers: Dict[str, str] = field(default_factory=dict)
    enabled: bool = True
    retry_count: int = 3
    timeout: int = 10


@dataclass
class MQTTConfig:
    """MQTT broker configuration."""
    broker: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    topic_prefix: str = "sentinelsight"
    qos: int = 1
    enabled: bool = False


class EventPublisher:
    """
    Publishes events to external systems via MQTT and Webhooks.
    Supports async publishing with retry logic.
    """
    
    def __init__(self):
        self.webhooks: Dict[str, WebhookConfig] = {}
        self.mqtt_config: Optional[MQTTConfig] = None
        self.mqtt_client = None
        
        # Event queue for async processing
        self.event_queue: queue.Queue = queue.Queue(maxsize=1000)
        self.running = True
        
        # Start publisher thread
        self.publisher_thread = threading.Thread(
            target=self._publisher_loop,
            daemon=True,
            name="event-publisher"
        )
        self.publisher_thread.start()
        
        logger.info("EventPublisher initialized")
    
    def add_webhook(self, config: WebhookConfig):
        """Add a webhook endpoint."""
        self.webhooks[config.id] = config
        logger.info(f"Added webhook: {config.id} -> {config.url}")
    
    def remove_webhook(self, webhook_id: str):
        """Remove a webhook endpoint."""
        if webhook_id in self.webhooks:
            del self.webhooks[webhook_id]
            logger.info(f"Removed webhook: {webhook_id}")
    
    def configure_mqtt(self, config: MQTTConfig):
        """Configure MQTT connection."""
        self.mqtt_config = config
        if config.enabled:
            self._connect_mqtt()
    
    def _connect_mqtt(self):
        """Connect to MQTT broker."""
        try:
            import paho.mqtt.client as mqtt
            
            self.mqtt_client = mqtt.Client()
            
            if self.mqtt_config.username:
                self.mqtt_client.username_pw_set(
                    self.mqtt_config.username, 
                    self.mqtt_config.password
                )
            
            self.mqtt_client.connect(
                self.mqtt_config.broker,
                self.mqtt_config.port,
                keepalive=60
            )
            self.mqtt_client.loop_start()
            
            logger.info(f"Connected to MQTT broker: {self.mqtt_config.broker}:{self.mqtt_config.port}")
        except ImportError:
            logger.warning("paho-mqtt not installed. MQTT publishing disabled.")
        except Exception as e:
            logger.error(f"Failed to connect to MQTT: {e}")
    
    def publish_event(self, event_data: dict):
        """Queue an event for publishing."""
        try:
            self.event_queue.put_nowait(event_data)
        except queue.Full:
            logger.warning("Event queue full, dropping event")
    
    def _publisher_loop(self):
        """Main publisher loop - processes events from queue."""
        while self.running:
            try:
                event = self.event_queue.get(timeout=1.0)
                
                # Publish to MQTT
                if self.mqtt_config and self.mqtt_config.enabled and self.mqtt_client:
                    self._publish_mqtt(event)
                
                # Publish to webhooks
                for webhook in self.webhooks.values():
                    if webhook.enabled and self._should_publish(event, webhook):
                        self._publish_webhook(event, webhook)
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Publisher error: {e}")
    
    def _should_publish(self, event: dict, webhook: WebhookConfig) -> bool:
        """Check if event should be published to webhook."""
        if "*" in webhook.events:
            return True
        return event.get("rule_type") in webhook.events
    
    def _publish_mqtt(self, event: dict):
        """Publish event to MQTT."""
        try:
            topic = f"{self.mqtt_config.topic_prefix}/events/{event.get('rule_type', 'unknown')}"
            payload = json.dumps(event, default=str)
            
            self.mqtt_client.publish(
                topic,
                payload,
                qos=self.mqtt_config.qos
            )
            logger.debug(f"Published to MQTT: {topic}")
        except Exception as e:
            logger.error(f"MQTT publish error: {e}")
    
    def _publish_webhook(self, event: dict, webhook: WebhookConfig):
        """Publish event to webhook (synchronous with retries)."""
        import requests
        
        for attempt in range(webhook.retry_count):
            try:
                response = requests.post(
                    webhook.url,
                    json=event,
                    headers=webhook.headers,
                    timeout=webhook.timeout
                )
                
                if response.status_code < 300:
                    logger.debug(f"Webhook {webhook.id} success: {response.status_code}")
                    return
                else:
                    logger.warning(f"Webhook {webhook.id} returned {response.status_code}")
                    
            except requests.exceptions.Timeout:
                logger.warning(f"Webhook {webhook.id} timeout (attempt {attempt + 1})")
            except Exception as e:
                logger.error(f"Webhook {webhook.id} error: {e}")
        
        logger.error(f"Webhook {webhook.id} failed after {webhook.retry_count} attempts")
    
    def get_stats(self) -> dict:
        """Get publisher statistics."""
        return {
            "queue_size": self.event_queue.qsize(),
            "webhooks_count": len(self.webhooks),
            "mqtt_connected": self.mqtt_client is not None and self.mqtt_client.is_connected() if self.mqtt_client else False
        }
    
    def shutdown(self):
        """Shutdown the publisher."""
        self.running = False
        
        if self.mqtt_client:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
        
        self.publisher_thread.join(timeout=5.0)
        logger.info("EventPublisher shutdown complete")


# Global publisher instance
event_publisher: Optional[EventPublisher] = None


def get_event_publisher() -> EventPublisher:
    """Get or create the global event publisher."""
    global event_publisher
    if event_publisher is None:
        event_publisher = EventPublisher()
    return event_publisher
