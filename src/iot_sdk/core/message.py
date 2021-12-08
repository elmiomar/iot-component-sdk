"""Message schema and types for component communication."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class MessageType(str, Enum):
    """Enumeration of all message types in the protocol."""

    # System messages
    SYSTEM_HEARTBEAT = "system.heartbeat"
    SYSTEM_REGISTER = "system.register"
    SYSTEM_DEREGISTER = "system.deregister"
    SYSTEM_DISCOVER = "system.discover"
    SYSTEM_CONFIG_UPDATE = "system.config.update"
    SYSTEM_CONFIG_ACK = "system.config.ack"
    SYSTEM_SHUTDOWN = "system.shutdown"
    SYSTEM_ERROR = "system.error"

    # Health messages
    HEALTH_CHECK = "health.check"
    HEALTH_REPORT = "health.report"
    HEALTH_DEGRADED = "health.degraded"
    HEALTH_RECOVERED = "health.recovered"

    # State messages
    STATE_CHANGED = "state.changed"
    STATE_REQUEST = "state.request"
    STATE_SNAPSHOT = "state.snapshot"

    # Data messages
    SENSOR_READING = "sensor.reading"
    SENSOR_BATCH = "sensor.batch"
    ACTUATOR_COMMAND = "actuator.command"
    ACTUATOR_STATUS = "actuator.status"
    ACTUATOR_ACK = "actuator.ack"
    PROCESSOR_OUTPUT = "processor.output"

    # Alert messages
    ALERT_TRIGGERED = "alert.triggered"
    ALERT_CLEARED = "alert.cleared"


class Priority(str, Enum):
    """Message priority levels."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class Message(BaseModel):
    """
    The fundamental unit of communication between components.

    All component communication uses structured messages with strict schemas.
    Messages are immutable once created and contain all routing and correlation
    information needed for proper delivery and tracing.
    """

    # Identity
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: MessageType
    version: str = "1.0"

    # Routing
    source: str = Field(..., description="Source component ID")
    target: str | None = Field(None, description="Target component ID (None = broadcast)")
    topic: str = Field(..., description="Topic for pub/sub routing")

    # Timing
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = Field(None, description="Message TTL")

    # Payload
    payload: dict[str, Any] = Field(default_factory=dict)

    # Correlation
    correlation_id: str | None = Field(None, description="Links request/response pairs")
    causation_id: str | None = Field(None, description="Links to causing message")
    sequence: int | None = Field(None, description="For ordered delivery")

    # Metadata
    metadata: dict[str, Any] = Field(default_factory=dict)
    priority: Priority = Priority.NORMAL

    model_config = {"frozen": True}

    @field_validator("topic")
    @classmethod
    def validate_topic(cls, v: str) -> str:
        """Validate topic follows MQTT conventions."""
        if not v:
            raise ValueError("Topic cannot be empty")
        if v.startswith("/") or v.endswith("/"):
            raise ValueError("Topic should not start or end with /")
        return v

    def reply(
        self,
        type: MessageType,
        source: str,
        payload: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Message:
        """Create a reply message with proper correlation."""
        return Message(
            type=type,
            source=source,
            target=self.source,
            topic=f"reply/{self.source}",
            correlation_id=self.id,
            causation_id=self.id,
            payload=payload or {},
            **kwargs,
        )

    def forward(
        self,
        source: str,
        topic: str,
        target: str | None = None,
        **kwargs: Any,
    ) -> Message:
        """Create a forwarded message maintaining causation chain."""
        return Message(
            type=self.type,
            source=source,
            target=target,
            topic=topic,
            correlation_id=self.correlation_id or self.id,
            causation_id=self.id,
            payload=self.payload,
            priority=self.priority,
            metadata={**self.metadata, "forwarded_from": self.source},
            **kwargs,
        )

    def is_expired(self) -> bool:
        """Check if the message has expired."""
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at


# Payload schemas for validation
class SensorReadingPayload(BaseModel):
    """Payload schema for sensor.reading messages."""

    value: float
    unit: str
    quality: str = "good"
    sensor_type: str
    location: dict[str, str] | None = None


class ActuatorCommandPayload(BaseModel):
    """Payload schema for actuator.command messages."""

    action: str
    state: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    priority: str = "normal"
    require_ack: bool = False


class ActuatorStatusPayload(BaseModel):
    """Payload schema for actuator.status messages."""

    state: str
    target_state: str | None = None
    transitioning: bool = False
    error: str | None = None


class HeartbeatPayload(BaseModel):
    """Payload schema for system.heartbeat messages."""

    status: str
    health: str
    uptime_seconds: float
    metrics: dict[str, Any] = Field(default_factory=dict)


class RegisterPayload(BaseModel):
    """Payload schema for system.register messages."""

    component_type: str
    component_subtype: str | None = None
    version: str
    capabilities: list[str] = Field(default_factory=list)
    config_schema: dict[str, Any] | None = None
    topics: dict[str, list[str]] = Field(default_factory=dict)
    backend: str = "simulated"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ErrorPayload(BaseModel):
    """Payload schema for system.error messages."""

    error_code: str
    error_message: str
    details: dict[str, Any] = Field(default_factory=dict)
    recoverable: bool = True


class AlertPayload(BaseModel):
    """Payload schema for alert.triggered and alert.cleared messages."""

    alert_id: str
    alert_type: str
    severity: str  # info, warning, error, critical
    message: str
    threshold: float | None = None
    current_value: float | None = None
    details: dict[str, Any] = Field(default_factory=dict)


# Factory functions for common message types
def create_heartbeat(
    source: str,
    status: str,
    health: str,
    uptime_seconds: float,
    metrics: dict[str, Any] | None = None,
) -> Message:
    """Create a heartbeat message."""
    return Message(
        type=MessageType.SYSTEM_HEARTBEAT,
        source=source,
        topic=f"system/heartbeat/{source}",
        payload=HeartbeatPayload(
            status=status,
            health=health,
            uptime_seconds=uptime_seconds,
            metrics=metrics or {},
        ).model_dump(),
    )


def create_sensor_reading(
    source: str,
    topic: str,
    value: float,
    unit: str,
    sensor_type: str,
    quality: str = "good",
    location: dict[str, str] | None = None,
) -> Message:
    """Create a sensor reading message."""
    return Message(
        type=MessageType.SENSOR_READING,
        source=source,
        topic=topic,
        payload=SensorReadingPayload(
            value=value,
            unit=unit,
            quality=quality,
            sensor_type=sensor_type,
            location=location,
        ).model_dump(),
    )


def create_actuator_command(
    source: str,
    target: str,
    topic: str,
    action: str,
    state: str | None = None,
    parameters: dict[str, Any] | None = None,
    require_ack: bool = False,
) -> Message:
    """Create an actuator command message."""
    return Message(
        type=MessageType.ACTUATOR_COMMAND,
        source=source,
        target=target,
        topic=topic,
        payload=ActuatorCommandPayload(
            action=action,
            state=state,
            parameters=parameters or {},
            require_ack=require_ack,
        ).model_dump(),
    )


def create_error(
    source: str,
    error_code: str,
    error_message: str,
    details: dict[str, Any] | None = None,
    recoverable: bool = True,
) -> Message:
    """Create an error message."""
    return Message(
        type=MessageType.SYSTEM_ERROR,
        source=source,
        topic=f"system/errors/{source}",
        priority=Priority.HIGH,
        payload=ErrorPayload(
            error_code=error_code,
            error_message=error_message,
            details=details or {},
            recoverable=recoverable,
        ).model_dump(),
    )


def create_alert(
    source: str,
    alert_id: str,
    alert_type: str,
    severity: str,
    message: str,
    triggered: bool = True,
    threshold: float | None = None,
    current_value: float | None = None,
    details: dict[str, Any] | None = None,
) -> Message:
    """Create an alert message."""
    return Message(
        type=MessageType.ALERT_TRIGGERED if triggered else MessageType.ALERT_CLEARED,
        source=source,
        topic=f"alerts/{alert_type}/{source}",
        priority=Priority.HIGH if severity in ("error", "critical") else Priority.NORMAL,
        payload=AlertPayload(
            alert_id=alert_id,
            alert_type=alert_type,
            severity=severity,
            message=message,
            threshold=threshold,
            current_value=current_value,
            details=details or {},
        ).model_dump(),
    )
