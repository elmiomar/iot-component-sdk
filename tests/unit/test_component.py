"""Tests for component module."""

import asyncio

import pytest

from iot_sdk.core.component import Component, ComponentConfig, ComponentStatus, Health
from iot_sdk.core.broker import LocalBroker
from iot_sdk.core.message import Message, MessageType


class SimpleComponent(Component):
    """A simple component for testing."""

    component_type = "simple"

    def __init__(self, config: ComponentConfig | dict, broker: LocalBroker | None = None):
        super().__init__(config, broker)
        self.started = False
        self.stopped = False

    async def _do_start(self) -> None:
        self.started = True

    async def _do_stop(self) -> None:
        self.stopped = True

    def _get_capabilities(self) -> list[str]:
        return ["simple"]


class TestComponentConfig:
    """Tests for ComponentConfig."""

    def test_basic_config(self) -> None:
        """Test basic configuration."""
        config = ComponentConfig(id="test-1", name="Test Component")

        assert config.id == "test-1"
        assert config.name == "Test Component"
        assert config.backend == "simulated"  # default
        assert config.heartbeat_interval == 30.0  # default

    def test_config_defaults(self) -> None:
        """Test configuration defaults."""
        config = ComponentConfig(id="test-1")

        assert config.name is None
        assert config.backend == "simulated"
        assert config.metadata == {}

    def test_config_from_dict(self) -> None:
        """Test creating config from dictionary."""
        config = ComponentConfig(**{
            "id": "test-1",
            "name": "Test",
            "backend": "mock",
            "custom_field": "value",  # extra field allowed
        })

        assert config.id == "test-1"
        assert config.backend == "mock"


class TestComponent:
    """Tests for the Component base class."""

    @pytest.mark.asyncio
    async def test_component_creation(self) -> None:
        """Test creating a component."""
        config = ComponentConfig(id="test-1", name="Test Component")
        component = SimpleComponent(config)

        assert component.id == "test-1"
        assert component.name == "Test Component"
        assert component.status == ComponentStatus.INITIALIZING
        assert component.health == Health.HEALTHY

    @pytest.mark.asyncio
    async def test_component_from_dict(self) -> None:
        """Test creating component from dictionary config."""
        component = SimpleComponent({"id": "test-1", "name": "Test"})

        assert component.id == "test-1"
        assert component.name == "Test"

    @pytest.mark.asyncio
    async def test_component_name_defaults_to_id(self) -> None:
        """Test that name defaults to id if not provided."""
        component = SimpleComponent({"id": "test-1"})

        assert component.name == "test-1"

    @pytest.mark.asyncio
    async def test_start_stop(self) -> None:
        """Test starting and stopping a component."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)

            assert not component.started
            assert component.status == ComponentStatus.INITIALIZING

            await component.start()

            assert component.started
            assert component.status == ComponentStatus.RUNNING

            await component.stop()

            assert component.stopped
            assert component.status == ComponentStatus.STOPPED

    @pytest.mark.asyncio
    async def test_start_already_running(self) -> None:
        """Test that starting an already running component is a no-op."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)

            await component.start()
            await component.start()  # Should not raise

            assert component.status == ComponentStatus.RUNNING

            await component.stop()

    @pytest.mark.asyncio
    async def test_stop_already_stopped(self) -> None:
        """Test that stopping an already stopped component is a no-op."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)

            await component.start()
            await component.stop()
            await component.stop()  # Should not raise

            assert component.status == ComponentStatus.STOPPED

    @pytest.mark.asyncio
    async def test_restart(self) -> None:
        """Test restarting a component."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)

            await component.start()
            await component.restart()

            assert component.status == ComponentStatus.RUNNING

            await component.stop()

    @pytest.mark.asyncio
    async def test_get_state(self) -> None:
        """Test getting component state."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1", "name": "Test"}, broker)
            await component.start()

            state = component.get_state()

            assert state.id == "test-1"
            assert state.name == "Test"
            assert state.component_type == "simple"
            assert state.status == ComponentStatus.RUNNING
            assert state.health == Health.HEALTHY
            assert state.start_time is not None

            await component.stop()

    @pytest.mark.asyncio
    async def test_publish_requires_broker(self) -> None:
        """Test that publish requires a broker."""
        component = SimpleComponent({"id": "test-1"})

        msg = Message(
            type=MessageType.SENSOR_READING,
            source="test-1",
            topic="sensors/test",
        )

        with pytest.raises(RuntimeError, match="No broker attached"):
            await component.publish(msg)

    @pytest.mark.asyncio
    async def test_publish_message(self) -> None:
        """Test publishing a message."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)
            await component.start()

            msg = Message(
                type=MessageType.SENSOR_READING,
                source="test-1",
                topic="sensors/test",
                payload={"value": 25.0},
            )

            await component.publish(msg)

            # Check message was published
            history = broker.message_history
            # Find our message (there may be registration/heartbeat messages too)
            sensor_msgs = [m for m in history if m.type == MessageType.SENSOR_READING]
            assert len(sensor_msgs) >= 1

            await component.stop()

    @pytest.mark.asyncio
    async def test_subscribe(self) -> None:
        """Test subscribing to topics."""
        received: list[Message] = []

        def handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)
            await component.start()

            await component.subscribe("test/topic", handler)

            # Publish a message to that topic
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="other",
                topic="test/topic",
            ))

            assert len(received) == 1

            await component.stop()

    @pytest.mark.asyncio
    async def test_set_health(self) -> None:
        """Test setting component health."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)
            await component.start()

            assert component.health == Health.HEALTHY

            component.set_health(Health.DEGRADED, "High latency")

            assert component.health == Health.DEGRADED

            await component.stop()


class TestComponentLifecycle:
    """Tests for component lifecycle management."""

    @pytest.mark.asyncio
    async def test_error_during_start(self) -> None:
        """Test error handling during component start."""

        class FailingComponent(Component):
            component_type = "failing"

            async def _do_start(self) -> None:
                raise ValueError("Start failed")

            async def _do_stop(self) -> None:
                pass

        async with LocalBroker() as broker:
            component = FailingComponent({"id": "test-1"}, broker)

            with pytest.raises(ValueError, match="Start failed"):
                await component.start()

            assert component.status == ComponentStatus.ERROR
            assert component.health == Health.UNHEALTHY
            assert component.get_state().error_count == 1

    @pytest.mark.asyncio
    async def test_message_counts(self) -> None:
        """Test message count tracking."""
        async with LocalBroker() as broker:
            component = SimpleComponent({"id": "test-1"}, broker)
            await component.start()

            initial_sent = component.get_state().message_count_sent

            # Publish some messages
            for _ in range(3):
                await component.publish(Message(
                    type=MessageType.SENSOR_READING,
                    source="test-1",
                    topic="sensors/test",
                ))

            state = component.get_state()
            assert state.message_count_sent == initial_sent + 3

            await component.stop()


class TestTopicMatching:
    """Tests for topic matching in components."""

    @pytest.mark.asyncio
    async def test_exact_match(self) -> None:
        """Test exact topic matching."""
        component = SimpleComponent({"id": "test-1"})

        assert component._topic_matches("sensors/temp", "sensors/temp")
        assert not component._topic_matches("sensors/temp", "sensors/humidity")

    @pytest.mark.asyncio
    async def test_plus_wildcard(self) -> None:
        """Test + wildcard matching."""
        component = SimpleComponent({"id": "test-1"})

        assert component._topic_matches("sensors/+", "sensors/temp")
        assert component._topic_matches("sensors/+", "sensors/humidity")
        assert not component._topic_matches("sensors/+", "sensors/temp/zone1")

    @pytest.mark.asyncio
    async def test_hash_wildcard(self) -> None:
        """Test # wildcard matching."""
        component = SimpleComponent({"id": "test-1"})

        assert component._topic_matches("sensors/#", "sensors")
        assert component._topic_matches("sensors/#", "sensors/temp")
        assert component._topic_matches("sensors/#", "sensors/temp/zone1")
