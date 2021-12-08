"""Component registry for tracking and managing components."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, TypeVar

from pydantic import BaseModel, Field

from iot_sdk.core.component import Component, ComponentState, ComponentStatus, Health
from iot_sdk.core.message import Message, MessageType


class ComponentInfo(BaseModel):
    """Information about a registered component."""

    id: str
    name: str
    component_type: str
    version: str
    status: ComponentStatus
    health: Health
    registered_at: datetime
    last_seen: datetime
    capabilities: list[str] = Field(default_factory=list)
    topics_publish: list[str] = Field(default_factory=list)
    topics_subscribe: list[str] = Field(default_factory=list)
    backend: str = "simulated"
    metadata: dict[str, Any] = Field(default_factory=dict)


T = TypeVar("T", bound=Component)


class ComponentRegistry:
    """
    Registry for tracking components in a system.

    The registry maintains information about all components,
    their status, and their subscriptions. It can be used for:
    - Component discovery
    - Health monitoring
    - System topology visualization
    """

    def __init__(self) -> None:
        """Initialize the registry."""
        self._components: dict[str, Component] = {}
        self._component_info: dict[str, ComponentInfo] = {}

    @property
    def component_count(self) -> int:
        """Get the number of registered components."""
        return len(self._components)

    def register(self, component: Component) -> None:
        """
        Register a component.

        Args:
            component: The component to register.
        """
        self._components[component.id] = component
        self._component_info[component.id] = ComponentInfo(
            id=component.id,
            name=component.name,
            component_type=component.component_type,
            version="1.0.0",
            status=component.status,
            health=component.health,
            registered_at=datetime.now(timezone.utc),
            last_seen=datetime.now(timezone.utc),
            backend=component.config.backend,
            metadata=component.config.metadata,
        )

    def unregister(self, component_id: str) -> None:
        """
        Unregister a component.

        Args:
            component_id: The ID of the component to unregister.
        """
        if component_id in self._components:
            del self._components[component_id]
        if component_id in self._component_info:
            del self._component_info[component_id]

    def get(self, component_id: str) -> Component | None:
        """
        Get a component by ID.

        Args:
            component_id: The component ID.

        Returns:
            The component, or None if not found.
        """
        return self._components.get(component_id)

    def get_info(self, component_id: str) -> ComponentInfo | None:
        """
        Get component info by ID.

        Args:
            component_id: The component ID.

        Returns:
            The component info, or None if not found.
        """
        return self._component_info.get(component_id)

    def get_all(self) -> list[Component]:
        """Get all registered components."""
        return list(self._components.values())

    def get_all_info(self) -> list[ComponentInfo]:
        """Get info for all registered components."""
        return list(self._component_info.values())

    def get_by_type(self, component_type: str) -> list[Component]:
        """
        Get all components of a specific type.

        Args:
            component_type: The component type to filter by.

        Returns:
            List of matching components.
        """
        return [
            c for c in self._components.values()
            if c.component_type == component_type
        ]

    def get_by_status(self, status: ComponentStatus) -> list[Component]:
        """
        Get all components with a specific status.

        Args:
            status: The status to filter by.

        Returns:
            List of matching components.
        """
        return [
            c for c in self._components.values()
            if c.status == status
        ]

    def get_by_health(self, health: Health) -> list[Component]:
        """
        Get all components with a specific health status.

        Args:
            health: The health status to filter by.

        Returns:
            List of matching components.
        """
        return [
            c for c in self._components.values()
            if c.health == health
        ]

    def update_from_heartbeat(self, message: Message) -> None:
        """
        Update component info from a heartbeat message.

        Args:
            message: The heartbeat message.
        """
        if message.type != MessageType.SYSTEM_HEARTBEAT:
            return

        component_id = message.source
        if component_id not in self._component_info:
            return

        info = self._component_info[component_id]
        payload = message.payload

        # Update mutable fields
        self._component_info[component_id] = ComponentInfo(
            id=info.id,
            name=info.name,
            component_type=info.component_type,
            version=info.version,
            status=ComponentStatus(payload.get("status", info.status.value)),
            health=Health(payload.get("health", info.health.value)),
            registered_at=info.registered_at,
            last_seen=datetime.now(timezone.utc),
            capabilities=info.capabilities,
            topics_publish=info.topics_publish,
            topics_subscribe=info.topics_subscribe,
            backend=info.backend,
            metadata=info.metadata,
        )

    def update_from_registration(self, message: Message) -> None:
        """
        Update component info from a registration message.

        Args:
            message: The registration message.
        """
        if message.type != MessageType.SYSTEM_REGISTER:
            return

        component_id = message.source
        payload = message.payload

        # If component exists, update; otherwise create new info
        existing = self._component_info.get(component_id)
        registered_at = existing.registered_at if existing else datetime.now(timezone.utc)

        topics = payload.get("topics", {})

        self._component_info[component_id] = ComponentInfo(
            id=component_id,
            name=payload.get("name", component_id),
            component_type=payload.get("component_type", "unknown"),
            version=payload.get("version", "1.0.0"),
            status=ComponentStatus.RUNNING,
            health=Health.HEALTHY,
            registered_at=registered_at,
            last_seen=datetime.now(timezone.utc),
            capabilities=payload.get("capabilities", []),
            topics_publish=topics.get("publishes", []),
            topics_subscribe=topics.get("subscribes", []),
            backend=payload.get("backend", "simulated"),
            metadata=payload.get("metadata", {}),
        )

    def handle_deregistration(self, message: Message) -> None:
        """
        Handle a deregistration message.

        Args:
            message: The deregistration message.
        """
        if message.type != MessageType.SYSTEM_DEREGISTER:
            return

        component_id = message.source
        if component_id in self._component_info:
            info = self._component_info[component_id]
            # Update status to stopped instead of removing
            self._component_info[component_id] = ComponentInfo(
                id=info.id,
                name=info.name,
                component_type=info.component_type,
                version=info.version,
                status=ComponentStatus.STOPPED,
                health=info.health,
                registered_at=info.registered_at,
                last_seen=datetime.now(timezone.utc),
                capabilities=info.capabilities,
                topics_publish=info.topics_publish,
                topics_subscribe=info.topics_subscribe,
                backend=info.backend,
                metadata=info.metadata,
            )

    def get_topology(self) -> dict[str, Any]:
        """
        Get the system topology.

        Returns a dictionary describing the components and their
        relationships based on topic subscriptions.

        Returns:
            Topology dictionary with nodes and edges.
        """
        nodes = []
        edges = []

        for info in self._component_info.values():
            nodes.append({
                "id": info.id,
                "name": info.name,
                "type": info.component_type,
                "status": info.status.value,
                "health": info.health.value,
            })

            # Create edges based on topic relationships
            for pub_topic in info.topics_publish:
                for other_info in self._component_info.values():
                    if other_info.id == info.id:
                        continue
                    for sub_topic in other_info.topics_subscribe:
                        if self._topic_could_match(pub_topic, sub_topic):
                            edges.append({
                                "source": info.id,
                                "target": other_info.id,
                                "topic": pub_topic,
                            })

        return {"nodes": nodes, "edges": edges}

    def _topic_could_match(self, pub_topic: str, sub_pattern: str) -> bool:
        """Check if a published topic could match a subscription pattern."""
        # Simple check - could be enhanced with proper MQTT matching
        pattern_parts = sub_pattern.split("/")
        topic_parts = pub_topic.split("/")

        for i, p in enumerate(pattern_parts):
            if p == "#":
                return True
            if i >= len(topic_parts):
                return False
            if p != "+" and p != topic_parts[i]:
                return False

        return len(pattern_parts) == len(topic_parts)

    def clear(self) -> None:
        """Clear all registered components."""
        self._components.clear()
        self._component_info.clear()
