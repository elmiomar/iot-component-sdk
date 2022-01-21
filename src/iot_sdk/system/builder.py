"""System builder for creating IoT systems from configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from iot_sdk.core.broker import LocalBroker, Broker
from iot_sdk.core.component import Component
from iot_sdk.core.registry import ComponentRegistry
from iot_sdk.simulation.engine import SimulationEngine, SimulationConfig
from iot_sdk.simulation.environment import EnvironmentConfig
from iot_sdk.system.factory import ComponentFactory, get_factory
from iot_sdk.system.loader import ConfigLoader, FullConfig


class SystemBuilder:
    """
    Builds IoT systems from configuration.

    Creates and wires together:
    - Broker for message passing
    - Component registry
    - Simulation engine (if in simulation mode)
    - All components from configuration
    """

    def __init__(
        self,
        factory: ComponentFactory | None = None,
        loader: ConfigLoader | None = None,
    ) -> None:
        """
        Initialize the system builder.

        Args:
            factory: Component factory (uses global if not provided).
            loader: Config loader (creates new if not provided).
        """
        self._factory = factory or get_factory()
        self._loader = loader or ConfigLoader()

    def build_from_file(self, config_path: str | Path) -> "BuiltSystem":
        """
        Build a system from a YAML configuration file.

        Args:
            config_path: Path to the YAML configuration file.

        Returns:
            Built system ready to start.
        """
        config = self._loader.load(config_path)
        return self.build(config)

    def build_from_dict(self, config_dict: dict[str, Any]) -> "BuiltSystem":
        """
        Build a system from a configuration dictionary.

        Args:
            config_dict: Configuration dictionary.

        Returns:
            Built system ready to start.
        """
        config = self._loader.load_dict(config_dict)
        return self.build(config)

    def build(self, config: FullConfig) -> "BuiltSystem":
        """
        Build a system from validated configuration.

        Args:
            config: Validated configuration object.

        Returns:
            Built system ready to start.
        """
        # Create broker
        broker = self._create_broker(config)

        # Create registry
        registry = ComponentRegistry()

        # Create simulation engine if needed
        simulation = None
        if config.system.mode in ("simulation", "hybrid"):
            simulation = self._create_simulation(config)

        # Create components
        components: list[Component] = []
        for comp_config in config.components:
            component = self._create_component(comp_config, broker, simulation)
            components.append(component)
            registry.register(component)

        return BuiltSystem(
            name=config.system.name,
            mode=config.system.mode,
            config=config,
            broker=broker,
            registry=registry,
            simulation=simulation,
            components=components,
        )

    def _create_broker(self, config: FullConfig) -> Broker:
        """Create the message broker."""
        broker_config = config.system.broker

        if broker_config.type == "local":
            return LocalBroker()
        elif broker_config.type == "mqtt":
            # TODO: Implement MQTT broker
            raise NotImplementedError("MQTT broker not yet implemented")
        else:
            raise ValueError(f"Unknown broker type: {broker_config.type}")

    def _create_simulation(self, config: FullConfig) -> SimulationEngine:
        """Create the simulation engine."""
        sim_config = config.system.simulation

        env_config = EnvironmentConfig(
            initial_hour=sim_config.environment.initial_hour,
            num_zones=sim_config.environment.num_zones,
        )

        engine_config = SimulationConfig(
            time_scale=sim_config.time_scale,
            tick_interval=sim_config.tick_interval,
            environment=env_config,
        )

        return SimulationEngine(engine_config)

    def _create_component(
        self,
        comp_config: Any,
        broker: Broker,
        simulation: SimulationEngine | None,
    ) -> Component:
        """Create a single component."""
        # Build config dict
        config_dict = {
            "id": comp_config.id,
            "name": comp_config.name or comp_config.id,
            "backend": comp_config.backend,
        }
        config_dict.update(comp_config.config)

        # Create component
        component = self._factory.create(comp_config.type, config_dict, broker)

        # Connect to simulation if available and component supports it
        if simulation is not None:
            if hasattr(component, "set_external_value_source"):
                component.set_external_value_source(simulation)
            if hasattr(component, "set_external_state_handler"):
                component.set_external_state_handler(simulation)

        return component


class BuiltSystem:
    """
    A fully built IoT system ready to run.

    Contains all the wired-up components, broker, and simulation.
    """

    def __init__(
        self,
        name: str,
        mode: str,
        config: FullConfig,
        broker: Broker,
        registry: ComponentRegistry,
        simulation: SimulationEngine | None,
        components: list[Component],
    ) -> None:
        """Initialize the built system."""
        self.name = name
        self.mode = mode
        self.config = config
        self.broker = broker
        self.registry = registry
        self.simulation = simulation
        self.components = components
        self._started = False

    @property
    def is_started(self) -> bool:
        """Check if the system has been started."""
        return self._started

    async def start(self) -> None:
        """Start all system components."""
        if self._started:
            return

        # Connect broker
        await self.broker.connect()

        # Start simulation
        if self.simulation is not None:
            await self.simulation.start()

        # Start all components
        for component in self.components:
            await component.start()

        self._started = True

    async def stop(self) -> None:
        """Stop all system components."""
        if not self._started:
            return

        # Stop components in reverse order
        for component in reversed(self.components):
            try:
                await component.stop()
            except Exception:
                pass  # Continue stopping other components

        # Stop simulation
        if self.simulation is not None:
            await self.simulation.stop()

        # Disconnect broker
        await self.broker.disconnect()

        self._started = False

    def get_component(self, component_id: str) -> Component | None:
        """Get a component by ID."""
        for component in self.components:
            if component.id == component_id:
                return component
        return None

    def get_components_by_type(self, component_type: str) -> list[Component]:
        """Get all components of a specific type."""
        return [c for c in self.components if c.component_type == component_type]

    def get_state(self) -> dict[str, Any]:
        """Get the current system state."""
        return {
            "name": self.name,
            "mode": self.mode,
            "started": self._started,
            "component_count": len(self.components),
            "components": [
                {
                    "id": c.id,
                    "name": c.name,
                    "type": c.component_type,
                    "state": c.state if hasattr(c, "state") else "unknown",
                }
                for c in self.components
            ],
            "simulation": self.simulation.get_state() if self.simulation else None,
        }
