"""Application state management for the API server."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
from typing import Any, Callable

from iot_sdk.core.broker import LocalBroker
from iot_sdk.core.message import Message
from iot_sdk.core.registry import ComponentRegistry
from iot_sdk.simulation.engine import SimulationEngine, SimulationConfig
from iot_sdk.api.websocket import manager as ws_manager


class AppState:
    """
    Holds the application state including broker, registry, simulation engine,
    and message history for the web UI.
    """

    def __init__(self) -> None:
        """Initialize application state."""
        self.broker: LocalBroker | None = None
        self.registry: ComponentRegistry | None = None
        self.simulation: SimulationEngine | None = None

        # System info
        self.system_name: str = "IoT System"
        self.mode: str = "simulation"
        self.start_time: datetime | None = None
        self.message_count: int = 0
        self.error_count: int = 0

        # Message history (ring buffer)
        self._message_history: deque[dict[str, Any]] = deque(maxlen=1000)

        # Sensor reading history (per sensor)
        self._sensor_history: dict[str, deque[dict[str, Any]]] = {}
        self._max_sensor_history = 500

        # Components registered via API
        self._components: dict[str, Any] = {}

        # Running flag
        self._running = False

    async def initialize(
        self,
        system_name: str = "IoT System",
        mode: str = "simulation",
        sim_config: SimulationConfig | None = None,
    ) -> None:
        """Initialize the application state with broker, registry, and simulation."""
        self.system_name = system_name
        self.mode = mode
        self.start_time = datetime.utcnow()

        # Create broker
        self.broker = LocalBroker()
        await self.broker.connect()

        # Create registry
        self.registry = ComponentRegistry()

        # Create simulation engine if in simulation mode
        if mode in ("simulation", "hybrid") and sim_config is not None:
            self.simulation = SimulationEngine(sim_config)

        # Subscribe to all messages for history and WebSocket broadcast
        await self.broker.subscribe("#", self._on_message)

        self._running = True

    async def shutdown(self) -> None:
        """Shutdown the application state."""
        self._running = False

        if self.simulation and self.simulation.running:
            await self.simulation.stop()

        # Stop all components
        for component in self._components.values():
            try:
                await component.stop()
            except Exception:
                pass

        if self.broker:
            await self.broker.disconnect()

    async def _on_message(self, message: Message) -> None:
        """Handle incoming messages - store history and broadcast to WebSocket."""
        self.message_count += 1

        # Store in message history
        msg_record = {
            "id": message.id,
            "type": message.type.value if hasattr(message.type, "value") else str(message.type),
            "source": message.source,
            "topic": message.topic,
            "timestamp": message.timestamp.isoformat(),
            "payload": message.payload,
            "correlation_id": message.correlation_id,
        }
        self._message_history.append(msg_record)

        # Store sensor readings separately
        if message.topic.startswith("sensors/") and "value" in message.payload:
            sensor_id = message.source
            if sensor_id not in self._sensor_history:
                self._sensor_history[sensor_id] = deque(maxlen=self._max_sensor_history)

            self._sensor_history[sensor_id].append({
                "timestamp": message.timestamp.isoformat(),
                "value": message.payload.get("value"),
                "unit": message.payload.get("unit", ""),
                "sensor_id": sensor_id,
            })

        # Broadcast to WebSocket clients
        ws_type = self._get_ws_message_type(message)
        await ws_manager.broadcast(ws_type, msg_record)

    def _get_ws_message_type(self, message: Message) -> str:
        """Map message type to WebSocket message type."""
        type_str = message.type.value if hasattr(message.type, "value") else str(message.type)

        if "sensor" in type_str.lower():
            return "sensor_reading"
        elif "actuator" in type_str.lower():
            return "actuator_status"
        elif "alert" in type_str.lower():
            return "alert"
        elif "heartbeat" in type_str.lower():
            return "heartbeat"
        else:
            return "message"

    def get_message_history(
        self,
        limit: int = 100,
        offset: int = 0,
        topic_filter: str | None = None,
        type_filter: str | None = None,
    ) -> tuple[list[dict[str, Any]], int, bool]:
        """Get message history with optional filtering."""
        messages = list(self._message_history)

        # Apply filters
        if topic_filter:
            messages = [m for m in messages if topic_filter in m["topic"]]
        if type_filter:
            messages = [m for m in messages if type_filter in m["type"]]

        # Reverse to get newest first
        messages = list(reversed(messages))

        total = len(messages)
        has_more = offset + limit < total

        return messages[offset : offset + limit], total, has_more

    def get_sensor_history(
        self,
        sensor_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get sensor reading history for a specific sensor."""
        if sensor_id not in self._sensor_history:
            return []

        readings = list(self._sensor_history[sensor_id])
        return list(reversed(readings))[:limit]

    def get_all_sensor_ids(self) -> list[str]:
        """Get list of all sensors that have readings."""
        return list(self._sensor_history.keys())

    def register_component(self, component_id: str, component: Any) -> None:
        """Register a component with the state."""
        self._components[component_id] = component

    def get_component(self, component_id: str) -> Any | None:
        """Get a registered component by ID."""
        return self._components.get(component_id)

    def get_all_components(self) -> dict[str, Any]:
        """Get all registered components."""
        return self._components.copy()

    @property
    def uptime_seconds(self) -> float:
        """Get system uptime in seconds."""
        if self.start_time is None:
            return 0.0
        return (datetime.utcnow() - self.start_time).total_seconds()

    @property
    def running(self) -> bool:
        """Check if the system is running."""
        return self._running


# Global app state instance
app_state = AppState()
