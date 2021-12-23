"""Tests for message module."""

from datetime import datetime, timezone, timedelta

import pytest

from iot_sdk.core.message import (
    Message,
    MessageType,
    Priority,
    create_heartbeat,
    create_sensor_reading,
    create_actuator_command,
    create_error,
    create_alert,
    SensorReadingPayload,
    ActuatorCommandPayload,
    HeartbeatPayload,
)


class TestMessage:
    """Tests for the Message class."""

    def test_create_basic_message(self) -> None:
        """Test creating a basic message."""
        msg = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp/zone1",
            payload={"value": 25.0},
        )

        assert msg.type == MessageType.SENSOR_READING
        assert msg.source == "sensor-1"
        assert msg.topic == "sensors/temp/zone1"
        assert msg.payload == {"value": 25.0}
        assert msg.id is not None
        assert msg.timestamp is not None
        assert msg.priority == Priority.NORMAL

    def test_message_id_is_uuid(self) -> None:
        """Test that message ID is a valid UUID."""
        msg = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
        )

        # UUID format: 8-4-4-4-12 hex characters
        parts = msg.id.split("-")
        assert len(parts) == 5
        assert len(parts[0]) == 8
        assert len(parts[1]) == 4
        assert len(parts[2]) == 4
        assert len(parts[3]) == 4
        assert len(parts[4]) == 12

    def test_message_is_immutable(self) -> None:
        """Test that messages are immutable (frozen)."""
        msg = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
        )

        with pytest.raises(Exception):  # Pydantic raises ValidationError
            msg.source = "sensor-2"  # type: ignore

    def test_topic_validation_empty(self) -> None:
        """Test that empty topics are rejected."""
        with pytest.raises(ValueError, match="Topic cannot be empty"):
            Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="",
            )

    def test_topic_validation_leading_slash(self) -> None:
        """Test that topics with leading slash are rejected."""
        with pytest.raises(ValueError, match="should not start or end with /"):
            Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="/sensors/temp",
            )

    def test_topic_validation_trailing_slash(self) -> None:
        """Test that topics with trailing slash are rejected."""
        with pytest.raises(ValueError, match="should not start or end with /"):
            Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp/",
            )

    def test_message_reply(self) -> None:
        """Test creating a reply message."""
        original = Message(
            type=MessageType.HEALTH_CHECK,
            source="system",
            topic="system/health/sensor-1",
            target="sensor-1",
        )

        reply = original.reply(
            type=MessageType.HEALTH_REPORT,
            source="sensor-1",
            payload={"status": "healthy"},
        )

        assert reply.type == MessageType.HEALTH_REPORT
        assert reply.source == "sensor-1"
        assert reply.target == "system"
        assert reply.correlation_id == original.id
        assert reply.causation_id == original.id
        assert reply.payload == {"status": "healthy"}

    def test_message_forward(self) -> None:
        """Test forwarding a message."""
        original = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp/zone1",
            payload={"value": 25.0},
        )

        forwarded = original.forward(
            source="gateway-1",
            topic="cloud/sensors/temp/zone1",
        )

        assert forwarded.type == MessageType.SENSOR_READING
        assert forwarded.source == "gateway-1"
        assert forwarded.topic == "cloud/sensors/temp/zone1"
        assert forwarded.correlation_id == original.id
        assert forwarded.causation_id == original.id
        assert forwarded.payload == original.payload
        assert forwarded.metadata["forwarded_from"] == "sensor-1"

    def test_message_expiration(self) -> None:
        """Test message expiration checking."""
        # Non-expiring message
        msg1 = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
        )
        assert not msg1.is_expired()

        # Expired message
        msg2 = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        assert msg2.is_expired()

        # Future expiration
        msg3 = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        assert not msg3.is_expired()


class TestMessageFactories:
    """Tests for message factory functions."""

    def test_create_heartbeat(self) -> None:
        """Test creating a heartbeat message."""
        msg = create_heartbeat(
            source="component-1",
            status="running",
            health="healthy",
            uptime_seconds=3600.0,
            metrics={"messages_sent": 100},
        )

        assert msg.type == MessageType.SYSTEM_HEARTBEAT
        assert msg.source == "component-1"
        assert msg.topic == "system/heartbeat/component-1"
        assert msg.payload["status"] == "running"
        assert msg.payload["health"] == "healthy"
        assert msg.payload["uptime_seconds"] == 3600.0
        assert msg.payload["metrics"]["messages_sent"] == 100

    def test_create_sensor_reading(self) -> None:
        """Test creating a sensor reading message."""
        msg = create_sensor_reading(
            source="sensor-1",
            topic="sensors/temp/zone1",
            value=25.5,
            unit="celsius",
            sensor_type="temperature",
            quality="good",
            location={"zone": "zone1"},
        )

        assert msg.type == MessageType.SENSOR_READING
        assert msg.source == "sensor-1"
        assert msg.topic == "sensors/temp/zone1"
        assert msg.payload["value"] == 25.5
        assert msg.payload["unit"] == "celsius"
        assert msg.payload["sensor_type"] == "temperature"
        assert msg.payload["quality"] == "good"
        assert msg.payload["location"]["zone"] == "zone1"

    def test_create_actuator_command(self) -> None:
        """Test creating an actuator command message."""
        msg = create_actuator_command(
            source="controller-1",
            target="pump-1",
            topic="commands/pump/zone1",
            action="set_state",
            state="on",
            parameters={"duration": 300},
            require_ack=True,
        )

        assert msg.type == MessageType.ACTUATOR_COMMAND
        assert msg.source == "controller-1"
        assert msg.target == "pump-1"
        assert msg.topic == "commands/pump/zone1"
        assert msg.payload["action"] == "set_state"
        assert msg.payload["state"] == "on"
        assert msg.payload["parameters"]["duration"] == 300
        assert msg.payload["require_ack"] is True

    def test_create_error(self) -> None:
        """Test creating an error message."""
        msg = create_error(
            source="sensor-1",
            error_code="SENSOR_FAILURE",
            error_message="Failed to read sensor",
            details={"pin": 4},
            recoverable=True,
        )

        assert msg.type == MessageType.SYSTEM_ERROR
        assert msg.source == "sensor-1"
        assert msg.priority == Priority.HIGH
        assert msg.payload["error_code"] == "SENSOR_FAILURE"
        assert msg.payload["error_message"] == "Failed to read sensor"
        assert msg.payload["details"]["pin"] == 4
        assert msg.payload["recoverable"] is True

    def test_create_alert_triggered(self) -> None:
        """Test creating an alert triggered message."""
        msg = create_alert(
            source="threshold-1",
            alert_id="alert-001",
            alert_type="low_moisture",
            severity="warning",
            message="Soil moisture below threshold",
            triggered=True,
            threshold=30.0,
            current_value=25.0,
        )

        assert msg.type == MessageType.ALERT_TRIGGERED
        assert msg.payload["alert_id"] == "alert-001"
        assert msg.payload["alert_type"] == "low_moisture"
        assert msg.payload["severity"] == "warning"
        assert msg.payload["threshold"] == 30.0
        assert msg.payload["current_value"] == 25.0

    def test_create_alert_cleared(self) -> None:
        """Test creating an alert cleared message."""
        msg = create_alert(
            source="threshold-1",
            alert_id="alert-001",
            alert_type="low_moisture",
            severity="warning",
            message="Soil moisture recovered",
            triggered=False,
        )

        assert msg.type == MessageType.ALERT_CLEARED


class TestPayloadSchemas:
    """Tests for payload schema validation."""

    def test_sensor_reading_payload(self) -> None:
        """Test SensorReadingPayload validation."""
        payload = SensorReadingPayload(
            value=25.5,
            unit="celsius",
            sensor_type="temperature",
        )

        assert payload.value == 25.5
        assert payload.unit == "celsius"
        assert payload.quality == "good"  # default
        assert payload.location is None

    def test_actuator_command_payload(self) -> None:
        """Test ActuatorCommandPayload validation."""
        payload = ActuatorCommandPayload(
            action="set_state",
            state="on",
        )

        assert payload.action == "set_state"
        assert payload.state == "on"
        assert payload.require_ack is False  # default

    def test_heartbeat_payload(self) -> None:
        """Test HeartbeatPayload validation."""
        payload = HeartbeatPayload(
            status="running",
            health="healthy",
            uptime_seconds=3600.0,
        )

        assert payload.status == "running"
        assert payload.health == "healthy"
        assert payload.uptime_seconds == 3600.0
        assert payload.metrics == {}  # default
