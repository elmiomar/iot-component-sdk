"""Base Component class with lifecycle management."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Any, Callable

from pydantic import BaseModel, Field

from iot_sdk.core.message import (
    Message,
    MessageType,
    Priority,
    create_heartbeat,
    create_error,
)

if TYPE_CHECKING:
    from iot_sdk.core.broker import Broker
    from iot_sdk.hal.backend import Backend


class ComponentStatus(str, Enum):
    """Component lifecycle status."""

    INITIALIZING = "initializing"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    STOPPED = "stopped"


class Health(str, Enum):
    """Component health status."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ComponentState(BaseModel):
    """Snapshot of component state."""

    id: str
    name: str
    component_type: str
    status: ComponentStatus
    health: Health
    last_heartbeat: datetime | None = None
    start_time: datetime | None = None
    error_count: int = 0
    message_count_sent: int = 0
    message_count_received: int = 0
    last_error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ComponentConfig(BaseModel):
    """Base configuration for components."""

    id: str
    name: str | None = None
    backend: str = "simulated"
    heartbeat_interval: float = 30.0
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


MessageHandler = Callable[[Message], None]


class Component(ABC):
    """
    Base class for all IoT components.

    A component encapsulates a single capability (sensor reading, data processing,
    actuation, etc.) and exposes a standard interface for communication via messages.

    Subclasses must implement:
    - component_type: Class attribute defining the component type
    - _do_start(): Called when component starts
    - _do_stop(): Called when component stops
    """

    component_type: str = "base"
    config_schema: dict[str, Any] = {}

    def __init__(
        self,
        config: ComponentConfig | dict[str, Any],
        broker: Broker | None = None,
    ) -> None:
        """
        Initialize the component.

        Args:
            config: Component configuration
            broker: Message broker for communication
        """
        if isinstance(config, dict):
            config = ComponentConfig(**config)

        self._config = config
        self._broker = broker
        self._backend: Backend | None = None

        # State
        self._status = ComponentStatus.INITIALIZING
        self._health = Health.HEALTHY
        self._start_time: datetime | None = None
        self._last_heartbeat: datetime | None = None
        self._error_count = 0
        self._last_error: str | None = None
        self._message_count_sent = 0
        self._message_count_received = 0

        # Subscriptions
        self._subscriptions: dict[str, list[MessageHandler]] = {}

        # Background tasks
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._running = False

    @property
    def id(self) -> str:
        """Get the component ID."""
        return self._config.id

    @property
    def name(self) -> str:
        """Get the component name."""
        return self._config.name or self._config.id

    @property
    def config(self) -> ComponentConfig:
        """Get the component configuration."""
        return self._config

    @property
    def status(self) -> ComponentStatus:
        """Get the current status."""
        return self._status

    @property
    def health(self) -> Health:
        """Get the current health."""
        return self._health

    @property
    def broker(self) -> Broker | None:
        """Get the message broker."""
        return self._broker

    @broker.setter
    def broker(self, broker: Broker) -> None:
        """Set the message broker."""
        self._broker = broker

    @property
    def backend(self) -> Backend | None:
        """Get the hardware backend."""
        return self._backend

    @backend.setter
    def backend(self, backend: Backend) -> None:
        """Set the hardware backend."""
        self._backend = backend

    def get_state(self) -> ComponentState:
        """Get a snapshot of the component state."""
        return ComponentState(
            id=self.id,
            name=self.name,
            component_type=self.component_type,
            status=self._status,
            health=self._health,
            last_heartbeat=self._last_heartbeat,
            start_time=self._start_time,
            error_count=self._error_count,
            message_count_sent=self._message_count_sent,
            message_count_received=self._message_count_received,
            last_error=self._last_error,
            metadata=self._config.metadata,
        )

    async def start(self) -> None:
        """Start the component."""
        if self._status == ComponentStatus.RUNNING:
            return

        try:
            self._status = ComponentStatus.INITIALIZING
            self._start_time = datetime.now(timezone.utc)

            # Initialize backend if needed
            if self._backend is not None:
                await self._backend.initialize()

            # Subscribe to system topics
            await self._subscribe_system_topics()

            # Call subclass start
            await self._do_start()

            # Start heartbeat
            self._running = True
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

            self._status = ComponentStatus.RUNNING
            self._health = Health.HEALTHY

            # Publish registration
            await self._publish_registration()

        except Exception as e:
            self._status = ComponentStatus.ERROR
            self._health = Health.UNHEALTHY
            self._last_error = str(e)
            self._error_count += 1
            raise

    async def stop(self) -> None:
        """Stop the component."""
        if self._status == ComponentStatus.STOPPED:
            return

        try:
            self._running = False

            # Cancel heartbeat task
            if self._heartbeat_task is not None:
                self._heartbeat_task.cancel()
                try:
                    await self._heartbeat_task
                except asyncio.CancelledError:
                    pass
                self._heartbeat_task = None

            # Publish deregistration
            await self._publish_deregistration()

            # Call subclass stop
            await self._do_stop()

            # Cleanup backend
            if self._backend is not None:
                await self._backend.cleanup()

            self._status = ComponentStatus.STOPPED

        except Exception as e:
            self._status = ComponentStatus.ERROR
            self._last_error = str(e)
            self._error_count += 1
            raise

    async def restart(self) -> None:
        """Restart the component."""
        await self.stop()
        await self.start()

    async def publish(self, message: Message) -> None:
        """Publish a message to the broker."""
        if self._broker is None:
            raise RuntimeError("No broker attached to component")

        await self._broker.publish(message)
        self._message_count_sent += 1

    async def subscribe(self, topic: str, handler: MessageHandler) -> None:
        """Subscribe to a topic with a handler."""
        if topic not in self._subscriptions:
            self._subscriptions[topic] = []
        self._subscriptions[topic].append(handler)

        if self._broker is not None:
            await self._broker.subscribe(topic, self._handle_message)

    async def unsubscribe(self, topic: str) -> None:
        """Unsubscribe from a topic."""
        if topic in self._subscriptions:
            del self._subscriptions[topic]

        if self._broker is not None:
            await self._broker.unsubscribe(topic)

    def _handle_message(self, message: Message) -> None:
        """Handle an incoming message."""
        self._message_count_received += 1

        # Find matching handlers
        for topic_pattern, handlers in self._subscriptions.items():
            if self._topic_matches(topic_pattern, message.topic):
                for handler in handlers:
                    try:
                        handler(message)
                    except Exception as e:
                        self._error_count += 1
                        self._last_error = f"Handler error: {e}"

    def _topic_matches(self, pattern: str, topic: str) -> bool:
        """Check if a topic matches a pattern (supports MQTT wildcards)."""
        pattern_parts = pattern.split("/")
        topic_parts = topic.split("/")

        for i, p in enumerate(pattern_parts):
            if p == "#":
                return True
            if i >= len(topic_parts):
                return False
            if p != "+" and p != topic_parts[i]:
                return False

        return len(pattern_parts) == len(topic_parts)

    async def _subscribe_system_topics(self) -> None:
        """Subscribe to system topics."""
        # Subscribe to config updates
        await self.subscribe(f"system/config/{self.id}", self._handle_config_update)
        # Subscribe to shutdown requests
        await self.subscribe("system/shutdown", self._handle_shutdown)
        # Subscribe to health checks
        await self.subscribe(f"system/health/{self.id}", self._handle_health_check)

    def _handle_config_update(self, message: Message) -> None:
        """Handle a configuration update message."""
        if message.type == MessageType.SYSTEM_CONFIG_UPDATE:
            # Subclasses can override this
            pass

    def _handle_shutdown(self, message: Message) -> None:
        """Handle a shutdown message."""
        if message.type == MessageType.SYSTEM_SHUTDOWN:
            asyncio.create_task(self.stop())

    def _handle_health_check(self, message: Message) -> None:
        """Handle a health check request."""
        if message.type == MessageType.HEALTH_CHECK:
            asyncio.create_task(self._publish_health_report())

    async def _heartbeat_loop(self) -> None:
        """Background task that sends periodic heartbeats."""
        while self._running:
            try:
                await self._publish_heartbeat()
                await asyncio.sleep(self._config.heartbeat_interval)
            except asyncio.CancelledError:
                break
            except Exception:
                # Don't let heartbeat errors stop the loop
                pass

    async def _publish_heartbeat(self) -> None:
        """Publish a heartbeat message."""
        if self._broker is None:
            return

        uptime = 0.0
        if self._start_time is not None:
            uptime = (datetime.now(timezone.utc) - self._start_time).total_seconds()

        message = create_heartbeat(
            source=self.id,
            status=self._status.value,
            health=self._health.value,
            uptime_seconds=uptime,
            metrics={
                "messages_sent": self._message_count_sent,
                "messages_received": self._message_count_received,
                "errors": self._error_count,
            },
        )

        await self.publish(message)
        self._last_heartbeat = datetime.now(timezone.utc)

    async def _publish_health_report(self) -> None:
        """Publish a health report message."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.HEALTH_REPORT,
            source=self.id,
            topic=f"system/health/report/{self.id}",
            payload={
                "status": self._status.value,
                "health": self._health.value,
                "error_count": self._error_count,
                "last_error": self._last_error,
            },
        )

        await self.publish(message)

    async def _publish_registration(self) -> None:
        """Publish a registration message."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.SYSTEM_REGISTER,
            source=self.id,
            topic="system/register",
            payload={
                "component_type": self.component_type,
                "version": "1.0.0",
                "capabilities": self._get_capabilities(),
                "topics": {
                    "publishes": self._get_publish_topics(),
                    "subscribes": list(self._subscriptions.keys()),
                },
                "backend": self._config.backend,
                "metadata": self._config.metadata,
            },
        )

        await self.publish(message)

    async def _publish_deregistration(self) -> None:
        """Publish a deregistration message."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.SYSTEM_DEREGISTER,
            source=self.id,
            topic="system/deregister",
            payload={"reason": "shutdown"},
        )

        await self.publish(message)

    async def _publish_error(
        self,
        error_code: str,
        error_message: str,
        details: dict[str, Any] | None = None,
        recoverable: bool = True,
    ) -> None:
        """Publish an error message."""
        if self._broker is None:
            return

        message = create_error(
            source=self.id,
            error_code=error_code,
            error_message=error_message,
            details=details,
            recoverable=recoverable,
        )

        self._error_count += 1
        self._last_error = error_message
        await self.publish(message)

    def _get_capabilities(self) -> list[str]:
        """Get the component's capabilities. Override in subclasses."""
        return []

    def _get_publish_topics(self) -> list[str]:
        """Get the topics this component publishes to. Override in subclasses."""
        return []

    @abstractmethod
    async def _do_start(self) -> None:
        """
        Start the component. Implement in subclasses.

        This is called after the broker is connected and system topics
        are subscribed. Initialize any resources here.
        """
        pass

    @abstractmethod
    async def _do_stop(self) -> None:
        """
        Stop the component. Implement in subclasses.

        This is called before the broker is disconnected. Clean up
        any resources here.
        """
        pass

    def set_health(self, health: Health, reason: str | None = None) -> None:
        """Set the component health status."""
        old_health = self._health
        self._health = health

        if old_health != health:
            # Publish health change
            if self._broker is not None:
                msg_type = (
                    MessageType.HEALTH_DEGRADED
                    if health != Health.HEALTHY
                    else MessageType.HEALTH_RECOVERED
                )
                message = Message(
                    type=msg_type,
                    source=self.id,
                    topic=f"system/health/{self.id}",
                    payload={
                        "previous": old_health.value,
                        "current": health.value,
                        "reason": reason,
                    },
                )
                asyncio.create_task(self.publish(message))

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} id={self.id} status={self._status.value}>"
