"""Tests for broker module."""

import asyncio

import pytest

from iot_sdk.core.broker import LocalBroker, LocalBrokerConfig
from iot_sdk.core.message import Message, MessageType


class TestLocalBroker:
    """Tests for the LocalBroker class."""

    @pytest.mark.asyncio
    async def test_connect_disconnect(self) -> None:
        """Test broker connection and disconnection."""
        broker = LocalBroker()

        assert not broker.is_connected

        await broker.connect()
        assert broker.is_connected

        await broker.disconnect()
        assert not broker.is_connected

    @pytest.mark.asyncio
    async def test_context_manager(self) -> None:
        """Test broker as async context manager."""
        async with LocalBroker() as broker:
            assert broker.is_connected

        assert not broker.is_connected

    @pytest.mark.asyncio
    async def test_publish_requires_connection(self) -> None:
        """Test that publish requires connection."""
        broker = LocalBroker()
        msg = Message(
            type=MessageType.SENSOR_READING,
            source="sensor-1",
            topic="sensors/temp",
        )

        with pytest.raises(RuntimeError, match="not connected"):
            await broker.publish(msg)

    @pytest.mark.asyncio
    async def test_subscribe_requires_connection(self) -> None:
        """Test that subscribe requires connection."""
        broker = LocalBroker()

        with pytest.raises(RuntimeError, match="not connected"):
            await broker.subscribe("sensors/#", lambda m: None)

    @pytest.mark.asyncio
    async def test_publish_and_subscribe(self) -> None:
        """Test basic publish/subscribe."""
        received: list[Message] = []

        def handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/temp", handler)

            msg = Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
                payload={"value": 25.0},
            )

            await broker.publish(msg)

        assert len(received) == 1
        assert received[0].payload["value"] == 25.0

    @pytest.mark.asyncio
    async def test_wildcard_plus(self) -> None:
        """Test single-level wildcard (+)."""
        received: list[Message] = []

        def handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/+/value", handler)

            # Should match
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp/value",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-2",
                topic="sensors/humidity/value",
            ))

            # Should not match
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-3",
                topic="sensors/temp/zone1/value",
            ))

        assert len(received) == 2

    @pytest.mark.asyncio
    async def test_wildcard_hash(self) -> None:
        """Test multi-level wildcard (#)."""
        received: list[Message] = []

        def handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/#", handler)

            # All should match
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-2",
                topic="sensors/temp/zone1",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-3",
                topic="sensors/temp/zone1/subzone",
            ))

            # Should not match
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-4",
                topic="actuators/pump",
            ))

        assert len(received) == 3

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self) -> None:
        """Test multiple subscribers to same topic."""
        received1: list[Message] = []
        received2: list[Message] = []

        def handler1(msg: Message) -> None:
            received1.append(msg)

        def handler2(msg: Message) -> None:
            received2.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/temp", handler1)
            await broker.subscribe("sensors/temp", handler2)

            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))

        assert len(received1) == 1
        assert len(received2) == 1

    @pytest.mark.asyncio
    async def test_unsubscribe(self) -> None:
        """Test unsubscribing from a topic."""
        received: list[Message] = []

        def handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/temp", handler)

            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))

            await broker.unsubscribe("sensors/temp")

            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-2",
                topic="sensors/temp",
            ))

        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_message_history(self) -> None:
        """Test message history tracking."""
        async with LocalBroker() as broker:
            for i in range(5):
                await broker.publish(Message(
                    type=MessageType.SENSOR_READING,
                    source=f"sensor-{i}",
                    topic="sensors/temp",
                ))

            history = broker.message_history
            assert len(history) == 5

    @pytest.mark.asyncio
    async def test_get_messages_by_topic(self) -> None:
        """Test filtering messages by topic."""
        async with LocalBroker() as broker:
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp/zone1",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-2",
                topic="sensors/humidity/zone1",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-3",
                topic="sensors/temp/zone2",
            ))

            temp_messages = broker.get_messages_by_topic("sensors/temp/#")
            assert len(temp_messages) == 2

    @pytest.mark.asyncio
    async def test_get_messages_by_source(self) -> None:
        """Test filtering messages by source."""
        async with LocalBroker() as broker:
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/humidity",
            ))
            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-2",
                topic="sensors/temp",
            ))

            messages = broker.get_messages_by_source("sensor-1")
            assert len(messages) == 2

    @pytest.mark.asyncio
    async def test_publish_count(self) -> None:
        """Test publish count tracking."""
        async with LocalBroker() as broker:
            assert broker.publish_count == 0

            for i in range(3):
                await broker.publish(Message(
                    type=MessageType.SENSOR_READING,
                    source="sensor-1",
                    topic="sensors/temp",
                ))

            assert broker.publish_count == 3

    @pytest.mark.asyncio
    async def test_async_handler(self) -> None:
        """Test async message handler."""
        received: list[Message] = []

        async def async_handler(msg: Message) -> None:
            await asyncio.sleep(0.01)
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/temp", async_handler)

            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))

        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_handler_error_does_not_stop_delivery(self) -> None:
        """Test that handler errors don't stop message delivery."""
        received: list[Message] = []

        def bad_handler(msg: Message) -> None:
            raise ValueError("Handler error")

        def good_handler(msg: Message) -> None:
            received.append(msg)

        async with LocalBroker() as broker:
            await broker.subscribe("sensors/temp", bad_handler)
            await broker.subscribe("sensors/temp", good_handler)

            await broker.publish(Message(
                type=MessageType.SENSOR_READING,
                source="sensor-1",
                topic="sensors/temp",
            ))

        # Good handler should still receive the message
        assert len(received) == 1


class TestTopicMatching:
    """Tests for MQTT-style topic matching."""

    @pytest.mark.asyncio
    async def test_exact_match(self) -> None:
        """Test exact topic matching."""
        broker = LocalBroker()
        assert broker._topic_matches("sensors/temp", "sensors/temp")
        assert not broker._topic_matches("sensors/temp", "sensors/humidity")
        assert not broker._topic_matches("sensors/temp", "sensors/temp/zone1")

    @pytest.mark.asyncio
    async def test_plus_wildcard(self) -> None:
        """Test + wildcard matching."""
        broker = LocalBroker()

        # + matches exactly one level
        assert broker._topic_matches("sensors/+", "sensors/temp")
        assert broker._topic_matches("sensors/+", "sensors/humidity")
        assert not broker._topic_matches("sensors/+", "sensors/temp/zone1")

        # + in middle
        assert broker._topic_matches("sensors/+/value", "sensors/temp/value")
        assert not broker._topic_matches("sensors/+/value", "sensors/temp/zone1/value")

    @pytest.mark.asyncio
    async def test_hash_wildcard(self) -> None:
        """Test # wildcard matching."""
        broker = LocalBroker()

        # # matches zero or more levels
        assert broker._topic_matches("sensors/#", "sensors")
        assert broker._topic_matches("sensors/#", "sensors/temp")
        assert broker._topic_matches("sensors/#", "sensors/temp/zone1")
        assert broker._topic_matches("sensors/#", "sensors/temp/zone1/value")

        assert not broker._topic_matches("sensors/#", "actuators/pump")

    @pytest.mark.asyncio
    async def test_combined_wildcards(self) -> None:
        """Test combined wildcards."""
        broker = LocalBroker()

        # + followed by #
        assert broker._topic_matches("sensors/+/#", "sensors/temp")
        assert broker._topic_matches("sensors/+/#", "sensors/temp/zone1")
        assert broker._topic_matches("sensors/+/#", "sensors/temp/zone1/value")
