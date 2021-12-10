"""Hardware Abstraction Layer backend interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field


class BackendType(str, Enum):
    """Types of hardware backends."""

    MOCK = "mock"
    SIMULATED = "simulated"
    REPLAY = "replay"
    HARDWARE = "hardware"


class BackendConfig(BaseModel):
    """Base configuration for backends."""

    type: BackendType = BackendType.SIMULATED

    model_config = {"extra": "allow"}


T = TypeVar("T")


class Backend(ABC, Generic[T]):
    """
    Abstract base class for hardware backends.

    The Backend provides a uniform interface for interacting with hardware,
    whether it's real physical hardware, a simulation, or a mock for testing.

    Type parameter T represents the type of value the backend reads/writes.
    """

    def __init__(self, config: BackendConfig | dict[str, Any] | None = None) -> None:
        """Initialize the backend."""
        if config is None:
            config = BackendConfig()
        elif isinstance(config, dict):
            config = BackendConfig(**config)
        self._config = config
        self._initialized = False

    @property
    def config(self) -> BackendConfig:
        """Get the backend configuration."""
        return self._config

    @property
    def is_initialized(self) -> bool:
        """Check if the backend is initialized."""
        return self._initialized

    @property
    @abstractmethod
    def backend_type(self) -> BackendType:
        """Get the backend type."""
        pass

    async def initialize(self) -> None:
        """
        Initialize the backend.

        Called once when the component starts. Override to perform
        any setup like GPIO initialization, I2C bus setup, etc.
        """
        self._initialized = True

    async def cleanup(self) -> None:
        """
        Clean up the backend.

        Called once when the component stops. Override to perform
        any cleanup like releasing GPIO pins, closing connections, etc.
        """
        self._initialized = False

    @abstractmethod
    async def read(self) -> T:
        """
        Read a value from the backend.

        Returns:
            The value read from the hardware/simulation.

        Raises:
            RuntimeError: If the backend is not initialized.
            IOError: If reading fails.
        """
        pass

    @abstractmethod
    async def write(self, value: T) -> None:
        """
        Write a value to the backend.

        Args:
            value: The value to write.

        Raises:
            RuntimeError: If the backend is not initialized.
            IOError: If writing fails.
        """
        pass


class SensorBackend(Backend[float]):
    """
    Backend interface for sensors.

    Sensors read values from the environment. The type is float to support
    most sensor readings (temperature, humidity, voltage, etc.).
    """

    @abstractmethod
    async def read(self) -> float:
        """Read a sensor value."""
        pass

    async def write(self, value: float) -> None:
        """Sensors don't write values."""
        raise NotImplementedError("Sensors are read-only")

    async def calibrate(self, reference_value: float) -> None:
        """
        Calibrate the sensor with a reference value.

        Override in subclasses that support calibration.
        """
        pass


class ActuatorBackend(Backend[bool | float | str]):
    """
    Backend interface for actuators.

    Actuators control devices. The type can be:
    - bool: On/off devices (relays, switches)
    - float: Analog control (motor speed, valve position)
    - str: State machines (multi-position valves)
    """

    def __init__(self, config: BackendConfig | dict[str, Any] | None = None) -> None:
        super().__init__(config)
        self._current_state: bool | float | str | None = None

    @property
    def current_state(self) -> bool | float | str | None:
        """Get the current actuator state."""
        return self._current_state

    async def read(self) -> bool | float | str:
        """Read the current actuator state."""
        if self._current_state is None:
            raise RuntimeError("Actuator state not initialized")
        return self._current_state

    @abstractmethod
    async def write(self, value: bool | float | str) -> None:
        """Set the actuator state."""
        pass

    async def set_state(self, state: bool | float | str) -> None:
        """
        Set the actuator to a specific state.

        This is an alias for write() with additional validation.
        """
        await self.write(state)

    async def turn_on(self) -> None:
        """Turn the actuator on (for boolean actuators)."""
        await self.write(True)

    async def turn_off(self) -> None:
        """Turn the actuator off (for boolean actuators)."""
        await self.write(False)

    async def toggle(self) -> None:
        """Toggle the actuator state (for boolean actuators)."""
        if isinstance(self._current_state, bool):
            await self.write(not self._current_state)
        else:
            raise TypeError("Toggle only supported for boolean actuators")


class BackendFactory:
    """Factory for creating backends based on configuration."""

    _registry: dict[str, type[Backend[Any]]] = {}

    @classmethod
    def register(cls, name: str, backend_class: type[Backend[Any]]) -> None:
        """Register a backend class."""
        cls._registry[name] = backend_class

    @classmethod
    def create(
        cls,
        backend_type: BackendType | str,
        config: dict[str, Any] | None = None,
    ) -> Backend[Any]:
        """
        Create a backend instance.

        Args:
            backend_type: The type of backend to create.
            config: Backend configuration.

        Returns:
            A backend instance.

        Raises:
            ValueError: If the backend type is not registered.
        """
        if isinstance(backend_type, BackendType):
            backend_type = backend_type.value

        if backend_type not in cls._registry:
            raise ValueError(f"Unknown backend type: {backend_type}")

        backend_class = cls._registry[backend_type]
        return backend_class(config)

    @classmethod
    def available_backends(cls) -> list[str]:
        """Get a list of available backend types."""
        return list(cls._registry.keys())
