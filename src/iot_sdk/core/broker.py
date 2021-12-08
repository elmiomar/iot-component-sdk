"""Message broker interface and implementations."""

from __future__ import annotations

import asyncio
import fnmatch
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any, Callable

from pydantic import BaseModel

from iot_sdk.core.message import Message


# Type alias for message handlers
MessageHandler = Callable[[Message], None]
AsyncMessageHandler = Callable[[Message], Any]  # Can be sync or async


class BrokerConfig(BaseModel):
    """Base configuration for brokers."""

    type: str = "local"

    model_config = {"extra": "allow"}


class Broker(ABC):
    """
    Abstract base class for message brokers.

    A broker handles message routing between components using a
    publish/subscribe pattern with topic-based routing.
    """

    def __init__(self, config: BrokerConfig | dict[str, Any] | None = None) -> None:
        """Initialize the broker."""
        if config is None:
            config = BrokerConfig()
        elif isinstance(config, dict):
            config = BrokerConfig(**config)
        self._config = config
        self._connected = False

    @property
    def config(self) -> BrokerConfig:
        """Get the broker configuration."""
        return self._config

    @property
    def is_connected(self) -> bool:
        """Check if the broker is connected."""
        return self._connected

    @abstractmethod
    async def connect(self) -> None:
        """Connect to the broker."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the broker."""
        pass

    @abstractmethod
    async def publish(self, message: Message) -> None:
        """
        Publish a message to the broker.

        Args:
            message: The message to publish.
        """
        pass

    @abstractmethod
    async def subscribe(self, topic: str, handler: MessageHandler) -> None:
        """
        Subscribe to a topic with a handler.

        Args:
            topic: The topic pattern to subscribe to (supports MQTT wildcards).
            handler: Callback function for received messages.
        """
        pass

    @abstractmethod
    async def unsubscribe(self, topic: str) -> None:
        """
        Unsubscribe from a topic.

        Args:
            topic: The topic pattern to unsubscribe from.
        """
        pass

    async def __aenter__(self) -> Broker:
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit."""
        await self.disconnect()


class LocalBrokerConfig(BrokerConfig):
    """Configuration for the local in-memory broker."""

    type: str = "local"
    queue_size: int = 1000
    enable_persistence: bool = False


class LocalBroker(Broker):
    """
    In-memory message broker for local/single-process use.

    Features:
    - Topic-based pub/sub with MQTT-style wildcards (+ and #)
    - Async message delivery
    - Message history for debugging
    - No external dependencies
    """

    def __init__(self, config: LocalBrokerConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = LocalBrokerConfig()
        elif isinstance(config, dict):
            config = LocalBrokerConfig(**config)
        super().__init__(config)
        self._local_config: LocalBrokerConfig = config  # type: ignore

        # Subscriptions: topic pattern -> list of handlers
        self._subscriptions: dict[str, list[MessageHandler]] = defaultdict(list)

        # Message history (for debugging)
        self._message_history: list[Message] = []
        self._max_history = 1000

        # Stats
        self._publish_count = 0
        self._deliver_count = 0

    @property
    def publish_count(self) -> int:
        """Get the total number of published messages."""
        return self._publish_count

    @property
    def deliver_count(self) -> int:
        """Get the total number of delivered messages."""
        return self._deliver_count

    @property
    def subscription_count(self) -> int:
        """Get the number of active subscriptions."""
        return sum(len(handlers) for handlers in self._subscriptions.values())

    @property
    def message_history(self) -> list[Message]:
        """Get the message history."""
        return self._message_history.copy()

    async def connect(self) -> None:
        """Connect the local broker (no-op for in-memory)."""
        self._connected = True

    async def disconnect(self) -> None:
        """Disconnect the local broker."""
        self._connected = False
        self._subscriptions.clear()

    async def publish(self, message: Message) -> None:
        """Publish a message to all matching subscribers."""
        if not self._connected:
            raise RuntimeError("Broker not connected")

        self._publish_count += 1

        # Store in history
        self._message_history.append(message)
        if len(self._message_history) > self._max_history:
            self._message_history.pop(0)

        # Find matching subscribers
        handlers_to_call: list[MessageHandler] = []
        for pattern, handlers in self._subscriptions.items():
            if self._topic_matches(pattern, message.topic):
                handlers_to_call.extend(handlers)

        # Deliver to handlers
        for handler in handlers_to_call:
            self._deliver_count += 1
            try:
                result = handler(message)
                # If handler is async, await it
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                # Log but don't fail on handler errors
                pass

    async def subscribe(self, topic: str, handler: MessageHandler) -> None:
        """Subscribe to a topic pattern."""
        if not self._connected:
            raise RuntimeError("Broker not connected")

        self._subscriptions[topic].append(handler)

    async def unsubscribe(self, topic: str) -> None:
        """Unsubscribe from a topic pattern."""
        if topic in self._subscriptions:
            del self._subscriptions[topic]

    def _topic_matches(self, pattern: str, topic: str) -> bool:
        """
        Check if a topic matches a pattern.

        Supports MQTT-style wildcards:
        - + matches exactly one level
        - # matches zero or more levels (must be last)

        Examples:
        - "sensors/+" matches "sensors/temp" but not "sensors/temp/zone1"
        - "sensors/#" matches "sensors", "sensors/temp", "sensors/temp/zone1"
        - "sensors/+/zone1" matches "sensors/temp/zone1"
        """
        pattern_parts = pattern.split("/")
        topic_parts = topic.split("/")

        i = 0
        for i, p in enumerate(pattern_parts):
            if p == "#":
                # # matches everything remaining
                return True

            if i >= len(topic_parts):
                # Pattern is longer than topic
                return False

            if p == "+":
                # + matches exactly one level
                continue

            if p != topic_parts[i]:
                return False

        # Check if we consumed all topic parts
        return len(pattern_parts) == len(topic_parts)

    def clear_history(self) -> None:
        """Clear the message history."""
        self._message_history.clear()

    def get_messages_by_topic(self, topic_pattern: str) -> list[Message]:
        """Get messages matching a topic pattern from history."""
        return [
            msg for msg in self._message_history
            if self._topic_matches(topic_pattern, msg.topic)
        ]

    def get_messages_by_type(self, message_type: str) -> list[Message]:
        """Get messages of a specific type from history."""
        return [
            msg for msg in self._message_history
            if msg.type.value == message_type
        ]

    def get_messages_by_source(self, source_id: str) -> list[Message]:
        """Get messages from a specific source from history."""
        return [
            msg for msg in self._message_history
            if msg.source == source_id
        ]
