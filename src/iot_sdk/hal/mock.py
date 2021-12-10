"""Mock backends for testing."""

from __future__ import annotations

from typing import Any

from iot_sdk.hal.backend import (
    Backend,
    BackendConfig,
    BackendType,
    SensorBackend,
    ActuatorBackend,
)


class MockBackendConfig(BackendConfig):
    """Configuration for mock backends."""

    type: BackendType = BackendType.MOCK
    value: float | bool | str = 0.0
    values: list[float | bool | str] | None = None
    raise_on_read: bool = False
    raise_on_write: bool = False
    error_message: str = "Mock error"


class MockBackend(Backend[Any]):
    """
    Mock backend for testing.

    Returns configurable static values or sequences of values.
    Can be configured to raise errors for testing error handling.
    """

    def __init__(self, config: MockBackendConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = MockBackendConfig()
        elif isinstance(config, dict):
            config = MockBackendConfig(**config)
        super().__init__(config)
        self._mock_config: MockBackendConfig = config  # type: ignore
        self._value_index = 0
        self._write_history: list[Any] = []

    @property
    def backend_type(self) -> BackendType:
        return BackendType.MOCK

    @property
    def write_history(self) -> list[Any]:
        """Get the history of values written to the backend."""
        return self._write_history

    def set_value(self, value: float | bool | str) -> None:
        """Set the value to return on next read."""
        self._mock_config.value = value

    def set_values(self, values: list[float | bool | str]) -> None:
        """Set a sequence of values to return on successive reads."""
        self._mock_config.values = values
        self._value_index = 0

    def reset(self) -> None:
        """Reset the backend state."""
        self._value_index = 0
        self._write_history.clear()

    async def read(self) -> float | bool | str:
        """Read from the mock backend."""
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        if self._mock_config.raise_on_read:
            raise IOError(self._mock_config.error_message)

        if self._mock_config.values is not None:
            if self._value_index >= len(self._mock_config.values):
                self._value_index = 0
            value = self._mock_config.values[self._value_index]
            self._value_index += 1
            return value

        return self._mock_config.value

    async def write(self, value: float | bool | str) -> None:
        """Write to the mock backend."""
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        if self._mock_config.raise_on_write:
            raise IOError(self._mock_config.error_message)

        self._write_history.append(value)
        self._mock_config.value = value


class MockSensorBackend(SensorBackend):
    """
    Mock sensor backend for testing.

    Returns configurable static values or sequences of values.
    Useful for deterministic unit tests.
    """

    def __init__(self, config: MockBackendConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = MockBackendConfig(value=25.0)
        elif isinstance(config, dict):
            config = MockBackendConfig(**config)
        super().__init__(config)
        self._mock_config: MockBackendConfig = config  # type: ignore
        self._value_index = 0
        self._read_count = 0

    @property
    def backend_type(self) -> BackendType:
        return BackendType.MOCK

    @property
    def read_count(self) -> int:
        """Get the number of times read() was called."""
        return self._read_count

    def set_value(self, value: float) -> None:
        """Set the value to return on next read."""
        self._mock_config.value = value

    def set_values(self, values: list[float]) -> None:
        """Set a sequence of values to return on successive reads."""
        self._mock_config.values = values  # type: ignore
        self._value_index = 0

    def reset(self) -> None:
        """Reset the backend state."""
        self._value_index = 0
        self._read_count = 0

    async def read(self) -> float:
        """Read from the mock sensor."""
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        if self._mock_config.raise_on_read:
            raise IOError(self._mock_config.error_message)

        self._read_count += 1

        if self._mock_config.values is not None:
            if self._value_index >= len(self._mock_config.values):
                self._value_index = 0
            value = self._mock_config.values[self._value_index]
            self._value_index += 1
            return float(value)

        return float(self._mock_config.value)


class MockActuatorBackend(ActuatorBackend):
    """
    Mock actuator backend for testing.

    Records all state changes for verification.
    Can be configured to fail for testing error handling.
    """

    def __init__(self, config: MockBackendConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = MockBackendConfig(value=False)
        elif isinstance(config, dict):
            config = MockBackendConfig(**config)
        super().__init__(config)
        self._mock_config: MockBackendConfig = config  # type: ignore
        self._state_history: list[bool | float | str] = []
        self._current_state = config.value

    @property
    def backend_type(self) -> BackendType:
        return BackendType.MOCK

    @property
    def state_history(self) -> list[bool | float | str]:
        """Get the history of state changes."""
        return self._state_history

    def reset(self) -> None:
        """Reset the backend state."""
        self._state_history.clear()
        self._current_state = self._mock_config.value

    async def initialize(self) -> None:
        """Initialize the mock actuator."""
        await super().initialize()
        self._current_state = self._mock_config.value

    async def write(self, value: bool | float | str) -> None:
        """Write to the mock actuator."""
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        if self._mock_config.raise_on_write:
            raise IOError(self._mock_config.error_message)

        self._state_history.append(value)
        self._current_state = value

    def set_should_fail(self, should_fail: bool, message: str = "Mock error") -> None:
        """Configure the backend to fail on writes."""
        self._mock_config.raise_on_write = should_fail
        self._mock_config.error_message = message
