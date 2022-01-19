"""Component factory for dynamic instantiation."""

from __future__ import annotations

from typing import Any, Type

from iot_sdk.core.component import Component
from iot_sdk.core.broker import Broker


class ComponentFactory:
    """
    Factory for creating components from configuration.

    Registers component types and creates instances dynamically
    based on type strings from YAML configuration.
    """

    def __init__(self) -> None:
        """Initialize the factory with built-in component types."""
        self._registry: dict[str, Type[Component]] = {}
        self._register_builtin_types()

    def _register_builtin_types(self) -> None:
        """Register all built-in component types."""
        # Sensors
        from iot_sdk.sensors.temperature import TemperatureSensor
        from iot_sdk.sensors.humidity import HumiditySensor
        from iot_sdk.sensors.soil_moisture import SoilMoistureSensor

        self.register("sensor.temperature", TemperatureSensor)
        self.register("sensor.humidity", HumiditySensor)
        self.register("sensor.soil_moisture", SoilMoistureSensor)

        # Actuators
        from iot_sdk.actuators.pump import Pump
        from iot_sdk.actuators.relay import Relay

        self.register("actuator.pump", Pump)
        self.register("actuator.relay", Relay)

        # Processors/Controllers
        from iot_sdk.processors.threshold import ThresholdProcessor
        from iot_sdk.processors.hysteresis import HysteresisController

        self.register("processor.threshold", ThresholdProcessor)
        self.register("controller.hysteresis", HysteresisController)

    def register(self, type_name: str, component_class: Type[Component]) -> None:
        """
        Register a component type.

        Args:
            type_name: The type string (e.g., "sensor.temperature").
            component_class: The component class to instantiate.
        """
        self._registry[type_name] = component_class

    def unregister(self, type_name: str) -> None:
        """
        Unregister a component type.

        Args:
            type_name: The type string to unregister.
        """
        if type_name in self._registry:
            del self._registry[type_name]

    def get_registered_types(self) -> list[str]:
        """Get list of all registered component types."""
        return list(self._registry.keys())

    def is_registered(self, type_name: str) -> bool:
        """Check if a type is registered."""
        return type_name in self._registry

    def create(
        self,
        type_name: str,
        config: dict[str, Any],
        broker: Broker | None = None,
    ) -> Component:
        """
        Create a component instance from configuration.

        Args:
            type_name: The component type string.
            config: Component configuration dictionary.
            broker: Optional broker instance.

        Returns:
            The created component instance.

        Raises:
            ValueError: If the type is not registered.
        """
        if type_name not in self._registry:
            available = ", ".join(sorted(self._registry.keys()))
            raise ValueError(
                f"Unknown component type: {type_name}. "
                f"Available types: {available}"
            )

        component_class = self._registry[type_name]
        return component_class(config, broker)

    def create_from_dict(
        self,
        component_config: dict[str, Any],
        broker: Broker | None = None,
    ) -> Component:
        """
        Create a component from a full configuration dict.

        The dict should have a 'type' key specifying the component type,
        and optionally a 'config' key with nested configuration.

        Args:
            component_config: Full component configuration with 'type' key.
            broker: Optional broker instance.

        Returns:
            The created component instance.

        Raises:
            ValueError: If 'type' key is missing or type is unknown.
        """
        if "type" not in component_config:
            raise ValueError("Component configuration must have a 'type' key")

        type_name = component_config["type"]

        # Build the config dict for the component
        # Copy all keys except 'type' and 'backend'
        config = {}
        for key, value in component_config.items():
            if key == "type":
                continue
            elif key == "config":
                # Flatten nested config
                config.update(value)
            else:
                config[key] = value

        return self.create(type_name, config, broker)


# Global factory instance
_factory: ComponentFactory | None = None


def get_factory() -> ComponentFactory:
    """Get the global component factory instance."""
    global _factory
    if _factory is None:
        _factory = ComponentFactory()
    return _factory
