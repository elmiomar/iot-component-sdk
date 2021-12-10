"""Simulated backends with realistic behavior modeling."""

from __future__ import annotations

import asyncio
import random
import time
from typing import Any

from pydantic import Field

from iot_sdk.hal.backend import (
    Backend,
    BackendConfig,
    BackendType,
    SensorBackend,
    ActuatorBackend,
)


class SimulatedBackendConfig(BackendConfig):
    """Configuration for simulated backends."""

    type: BackendType = BackendType.SIMULATED


class SimulatedSensorConfig(SimulatedBackendConfig):
    """Configuration for simulated sensor backends."""

    # Base value and variation
    base_value: float = 25.0
    noise_stddev: float = 1.0
    drift_rate: float = 0.0  # Units per second

    # Bounds
    min_value: float | None = None
    max_value: float | None = None

    # Failure simulation
    failure_probability: float = 0.0
    stuck_value: float | None = None

    # Response characteristics
    read_delay_ms: float = 0.0  # Simulated read latency
    response_curve: str = "linear"  # linear, logarithmic, exponential


class SimulatedActuatorConfig(SimulatedBackendConfig):
    """Configuration for simulated actuator backends."""

    # Initial state
    initial_state: bool | float | str = False

    # Response characteristics
    response_time_ms: float = 100.0  # Time to reach target state
    transition_steps: int = 10  # Steps for analog transitions

    # Failure simulation
    failure_probability: float = 0.0
    stuck_on: bool = False
    stuck_off: bool = False

    # Wear simulation
    max_cycles: int | None = None
    wear_failure_probability: float = 0.0


class SimulatedBackend(Backend[Any]):
    """
    Base simulated backend with realistic behavior modeling.

    Provides configurable noise, drift, failures, and latency.
    """

    def __init__(self, config: SimulatedBackendConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = SimulatedBackendConfig()
        elif isinstance(config, dict):
            config = SimulatedBackendConfig(**config)
        super().__init__(config)
        self._sim_config: SimulatedBackendConfig = config  # type: ignore
        self._start_time: float | None = None

    @property
    def backend_type(self) -> BackendType:
        return BackendType.SIMULATED

    async def initialize(self) -> None:
        """Initialize the simulated backend."""
        await super().initialize()
        self._start_time = time.time()

    async def read(self) -> Any:
        """Read from the simulated backend."""
        raise NotImplementedError("Subclasses must implement read()")

    async def write(self, value: Any) -> None:
        """Write to the simulated backend."""
        raise NotImplementedError("Subclasses must implement write()")


class SimulatedSensorBackend(SensorBackend):
    """
    Simulated sensor backend with realistic behavior.

    Features:
    - Gaussian noise
    - Gradual drift over time
    - Configurable failures (random, stuck value)
    - Read latency simulation
    - Value bounds
    """

    def __init__(self, config: SimulatedSensorConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = SimulatedSensorConfig()
        elif isinstance(config, dict):
            config = SimulatedSensorConfig(**config)
        super().__init__(config)
        self._sim_config: SimulatedSensorConfig = config  # type: ignore
        self._start_time: float | None = None
        self._current_drift: float = 0.0
        self._is_stuck: bool = False
        self._stuck_value: float = 0.0
        self._read_count: int = 0

        # External value source (for environment simulation)
        self._external_value: float | None = None

    @property
    def backend_type(self) -> BackendType:
        return BackendType.SIMULATED

    @property
    def read_count(self) -> int:
        """Get the number of reads performed."""
        return self._read_count

    def set_external_value(self, value: float) -> None:
        """
        Set an external value source.

        Used by environment simulators to inject realistic values
        based on environmental models.
        """
        self._external_value = value

    def clear_external_value(self) -> None:
        """Clear the external value source."""
        self._external_value = None

    async def initialize(self) -> None:
        """Initialize the simulated sensor."""
        await super().initialize()
        self._start_time = time.time()
        self._current_drift = 0.0
        self._is_stuck = False
        self._read_count = 0

    async def read(self) -> float:
        """
        Read a simulated sensor value.

        The value is computed as:
        base_value + drift + noise

        With optional failures and latency.
        """
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        self._read_count += 1

        # Simulate read latency
        if self._sim_config.read_delay_ms > 0:
            await asyncio.sleep(self._sim_config.read_delay_ms / 1000.0)

        # Check for random failure
        if random.random() < self._sim_config.failure_probability:
            raise IOError("Simulated sensor failure")

        # Return stuck value if stuck
        if self._is_stuck:
            return self._stuck_value

        # Check if we should become stuck
        if self._sim_config.stuck_value is not None:
            if random.random() < 0.01:  # 1% chance per read
                self._is_stuck = True
                self._stuck_value = self._sim_config.stuck_value
                return self._stuck_value

        # Get base value (external or configured)
        if self._external_value is not None:
            base = self._external_value
        else:
            base = self._sim_config.base_value

        # Apply drift
        if self._start_time is not None and self._sim_config.drift_rate != 0:
            elapsed = time.time() - self._start_time
            self._current_drift = self._sim_config.drift_rate * elapsed

        # Apply noise
        noise = random.gauss(0, self._sim_config.noise_stddev)

        # Calculate final value
        value = base + self._current_drift + noise

        # Apply bounds
        if self._sim_config.min_value is not None:
            value = max(value, self._sim_config.min_value)
        if self._sim_config.max_value is not None:
            value = min(value, self._sim_config.max_value)

        return value

    async def calibrate(self, reference_value: float) -> None:
        """Calibrate the sensor by adjusting the drift."""
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        # Calculate current reading without drift
        base = self._external_value or self._sim_config.base_value

        # Adjust drift to match reference
        self._current_drift = reference_value - base

    def reset_drift(self) -> None:
        """Reset the accumulated drift."""
        self._current_drift = 0.0
        self._start_time = time.time()

    def unstick(self) -> None:
        """Unstick a stuck sensor."""
        self._is_stuck = False


class SimulatedActuatorBackend(ActuatorBackend):
    """
    Simulated actuator backend with realistic behavior.

    Features:
    - Response time simulation (doesn't instantly change state)
    - Gradual transitions for analog actuators
    - Failure modes (stuck on, stuck off, random)
    - Wear simulation (degrades over cycles)
    """

    def __init__(self, config: SimulatedActuatorConfig | dict[str, Any] | None = None) -> None:
        if config is None:
            config = SimulatedActuatorConfig()
        elif isinstance(config, dict):
            config = SimulatedActuatorConfig(**config)
        super().__init__(config)
        self._sim_config: SimulatedActuatorConfig = config  # type: ignore
        self._target_state: bool | float | str | None = None
        self._transitioning: bool = False
        self._cycle_count: int = 0
        self._is_failed: bool = False
        self._failure_reason: str | None = None

    @property
    def backend_type(self) -> BackendType:
        return BackendType.SIMULATED

    @property
    def is_transitioning(self) -> bool:
        """Check if the actuator is transitioning to a new state."""
        return self._transitioning

    @property
    def target_state(self) -> bool | float | str | None:
        """Get the target state the actuator is transitioning to."""
        return self._target_state

    @property
    def cycle_count(self) -> int:
        """Get the number of state change cycles."""
        return self._cycle_count

    @property
    def is_failed(self) -> bool:
        """Check if the actuator has failed."""
        return self._is_failed

    @property
    def failure_reason(self) -> str | None:
        """Get the failure reason if failed."""
        return self._failure_reason

    async def initialize(self) -> None:
        """Initialize the simulated actuator."""
        await super().initialize()
        self._current_state = self._sim_config.initial_state
        self._target_state = None
        self._transitioning = False
        self._cycle_count = 0
        self._is_failed = False
        self._failure_reason = None

    async def write(self, value: bool | float | str) -> None:
        """
        Set the actuator to a new state.

        The transition may not be instant - check is_transitioning
        to see if the actuator is still changing state.
        """
        if not self._initialized:
            raise RuntimeError("Backend not initialized")

        # Check for failure conditions
        if self._is_failed:
            raise IOError(f"Actuator failed: {self._failure_reason}")

        if self._sim_config.stuck_on and value is False:
            raise IOError("Actuator stuck in ON position")

        if self._sim_config.stuck_off and value is True:
            raise IOError("Actuator stuck in OFF position")

        # Check for random failure
        if random.random() < self._sim_config.failure_probability:
            self._is_failed = True
            self._failure_reason = "Random failure"
            raise IOError("Simulated actuator failure")

        # Check wear-based failure
        if self._sim_config.max_cycles is not None:
            if self._cycle_count >= self._sim_config.max_cycles:
                self._is_failed = True
                self._failure_reason = "Exceeded maximum cycles"
                raise IOError("Actuator worn out")

            # Increasing failure probability as we approach max cycles
            wear_ratio = self._cycle_count / self._sim_config.max_cycles
            if random.random() < wear_ratio * self._sim_config.wear_failure_probability:
                self._is_failed = True
                self._failure_reason = "Wear-related failure"
                raise IOError("Actuator wear failure")

        # Set target state
        self._target_state = value
        self._transitioning = True
        self._cycle_count += 1

        # Simulate response time
        if self._sim_config.response_time_ms > 0:
            # For analog values, do gradual transition
            if isinstance(value, float) and isinstance(self._current_state, (int, float)):
                await self._gradual_transition(float(self._current_state), value)
            else:
                # For boolean/string, just wait
                await asyncio.sleep(self._sim_config.response_time_ms / 1000.0)

        # Update state
        self._current_state = value
        self._target_state = None
        self._transitioning = False

    async def _gradual_transition(self, start: float, end: float) -> None:
        """Perform a gradual transition from start to end value."""
        steps = self._sim_config.transition_steps
        step_time = self._sim_config.response_time_ms / 1000.0 / steps
        step_value = (end - start) / steps

        for i in range(steps):
            await asyncio.sleep(step_time)
            self._current_state = start + step_value * (i + 1)

    def repair(self) -> None:
        """Repair a failed actuator."""
        self._is_failed = False
        self._failure_reason = None

    def reset_cycles(self) -> None:
        """Reset the cycle counter."""
        self._cycle_count = 0
