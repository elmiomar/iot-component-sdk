"""Simulation engine orchestrating the complete simulation."""

from __future__ import annotations

import asyncio
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field

from iot_sdk.simulation.time_manager import TimeManager
from iot_sdk.simulation.environment import Environment, EnvironmentConfig
from iot_sdk.simulation.faults import FaultInjector, Fault, FaultType


class SimulationState(str, Enum):
    """Simulation states."""

    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


class SimulationConfig(BaseModel):
    """Configuration for the simulation engine."""

    # Time settings
    time_scale: float = Field(1.0, gt=0)  # Time multiplier
    tick_interval: float = Field(0.1, gt=0)  # Simulation seconds per tick

    # Environment
    environment: EnvironmentConfig = Field(default_factory=EnvironmentConfig)

    # Callbacks
    max_duration: float | None = None  # Maximum simulation duration (sim seconds)

    model_config = {"extra": "allow"}


class SimulationEngine:
    """
    Main simulation engine.

    Orchestrates:
    - Time management (real-time or accelerated)
    - Environment simulation
    - Fault injection
    - Component coordination

    Provides hooks for external systems to:
    - Subscribe to simulation ticks
    - Inject faults
    - Query environment state
    - Control simulation (start/stop/pause)
    """

    def __init__(self, config: SimulationConfig | dict[str, Any] | None = None) -> None:
        """Initialize the simulation engine."""
        if config is None:
            config = SimulationConfig()
        elif isinstance(config, dict):
            config = SimulationConfig(**config)

        self._config = config
        self._state = SimulationState.STOPPED

        # Core systems
        self._time_manager = TimeManager(config.time_scale)
        self._environment = Environment(config.environment)
        self._fault_injector = FaultInjector()

        # Callbacks
        self._tick_callbacks: list[Callable[[float, dict[str, Any]], Any]] = []
        self._state_change_callbacks: list[Callable[[SimulationState], Any]] = []

        # Task handle
        self._run_task: asyncio.Task[None] | None = None

    @property
    def state(self) -> SimulationState:
        """Get current simulation state."""
        return self._state

    @property
    def time_manager(self) -> TimeManager:
        """Get the time manager."""
        return self._time_manager

    @property
    def environment(self) -> Environment:
        """Get the environment."""
        return self._environment

    @property
    def fault_injector(self) -> FaultInjector:
        """Get the fault injector."""
        return self._fault_injector

    @property
    def elapsed_time(self) -> float:
        """Get elapsed simulation time in seconds."""
        return self._time_manager.elapsed

    @property
    def time_scale(self) -> float:
        """Get current time scale."""
        return self._time_manager.time_scale

    @property
    def running(self) -> bool:
        """Check if simulation is running."""
        return self._state == SimulationState.RUNNING

    @property
    def paused(self) -> bool:
        """Check if simulation is paused."""
        return self._state == SimulationState.PAUSED

    @time_scale.setter
    def time_scale(self, value: float) -> None:
        """Set time scale."""
        self._time_manager.time_scale = value

    def on_tick(self, callback: Callable[[float, dict[str, Any]], Any]) -> None:
        """
        Register a callback for each simulation tick.

        Args:
            callback: Function taking (elapsed_time, environment_state).
        """
        self._tick_callbacks.append(callback)

    def on_state_change(self, callback: Callable[[SimulationState], Any]) -> None:
        """
        Register a callback for simulation state changes.

        Args:
            callback: Function taking the new state.
        """
        self._state_change_callbacks.append(callback)

    async def start(self) -> None:
        """Start the simulation."""
        if self._state == SimulationState.RUNNING:
            return

        self._set_state(SimulationState.RUNNING)
        self._time_manager.resume()
        self._run_task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Stop the simulation."""
        if self._state == SimulationState.STOPPED:
            return

        self._set_state(SimulationState.STOPPED)

        if self._run_task is not None:
            self._run_task.cancel()
            try:
                await self._run_task
            except asyncio.CancelledError:
                pass
            self._run_task = None

    def pause(self) -> None:
        """Pause the simulation."""
        if self._state == SimulationState.RUNNING:
            self._set_state(SimulationState.PAUSED)
            self._time_manager.pause()

    def resume(self) -> None:
        """Resume the simulation."""
        if self._state == SimulationState.PAUSED:
            self._set_state(SimulationState.RUNNING)
            self._time_manager.resume()

    def reset(self) -> None:
        """Reset the simulation to initial state."""
        self._time_manager.reset()
        self._environment.reset()
        self._fault_injector.clear_faults()

    def step(self, dt: float | None = None) -> dict[str, Any]:
        """
        Advance simulation by one step (for manual stepping).

        Args:
            dt: Time step in simulation seconds. Uses config tick_interval if None.

        Returns:
            Current environment state.
        """
        if dt is None:
            dt = self._config.tick_interval

        self._time_manager.clock.advance(dt)
        return self._tick(dt)

    def inject_fault(
        self,
        fault_type: FaultType,
        target: str,
        duration: float | None = None,
        **parameters: Any,
    ) -> Fault:
        """
        Inject a fault immediately.

        Args:
            fault_type: Type of fault.
            target: Component ID to affect.
            duration: Fault duration (None = permanent).
            **parameters: Fault parameters.

        Returns:
            The created fault.
        """
        return self._fault_injector.inject(fault_type, target, duration, **parameters)

    def schedule_fault(
        self,
        fault_type: FaultType,
        target: str,
        at_time: float,
        duration: float | None = None,
        **parameters: Any,
    ) -> Fault:
        """
        Schedule a fault for later.

        Args:
            fault_type: Type of fault.
            target: Component ID.
            at_time: Simulation time to activate.
            duration: Fault duration.
            **parameters: Fault parameters.

        Returns:
            The created fault.
        """
        return self._fault_injector.schedule_fault(
            fault_type, target, at_time, duration, **parameters
        )

    def clear_faults(self, target: str | None = None) -> None:
        """Clear faults."""
        self._fault_injector.clear_faults(target)

    def get_sensor_value(self, sensor_id: str, zone: int = 0) -> dict[str, Any]:
        """
        Get a sensor value with fault injection applied.

        Args:
            sensor_id: The sensor component ID.
            zone: Environment zone for soil sensors.

        Returns:
            Dict with value and metadata.
        """
        values = self._environment.get_sensor_values(zone)

        # Determine which value based on sensor type
        if "temperature" in sensor_id.lower():
            value = values["temperature"]
        elif "humidity" in sensor_id.lower():
            value = values["humidity"]
        elif "soil" in sensor_id.lower() or "moisture" in sensor_id.lower():
            value = values["soil_moisture"]
        else:
            value = 0.0

        # Apply faults
        value, should_fail = self._fault_injector.apply_sensor_fault(sensor_id, value)

        return {
            "value": value,
            "should_fail": should_fail,
            "time": self.elapsed_time,
        }

    def set_actuator_state(self, actuator_id: str, state: bool, zone: int = 0) -> bool:
        """
        Set an actuator state, applying to environment.

        Args:
            actuator_id: The actuator component ID.
            state: Desired state (True = on).
            zone: Environment zone for pumps.

        Returns:
            Whether the operation succeeded.
        """
        # Apply faults
        state, should_fail = self._fault_injector.apply_actuator_fault(actuator_id, state)

        if should_fail:
            return False

        # Apply to environment
        if "pump" in actuator_id.lower() or "irrigation" in actuator_id.lower():
            if state:
                self._environment.start_irrigation(zone)
            else:
                self._environment.stop_irrigation(zone)

        return True

    def get_state(self) -> dict[str, Any]:
        """Get the complete simulation state."""
        return {
            "state": self._state.value,
            "elapsed_time": self.elapsed_time,
            "time_scale": self.time_scale,
            "environment": self._environment.get_state(),
            "faults": self._fault_injector.get_state(),
        }

    def _set_state(self, state: SimulationState) -> None:
        """Set simulation state and notify callbacks."""
        old_state = self._state
        self._state = state

        if old_state != state:
            for callback in self._state_change_callbacks:
                try:
                    callback(state)
                except Exception:
                    pass

    async def _run_loop(self) -> None:
        """Main simulation loop."""
        tick_interval = self._config.tick_interval

        while self._state != SimulationState.STOPPED:
            if self._state == SimulationState.PAUSED:
                await asyncio.sleep(0.1)
                continue

            # Check max duration
            if self._config.max_duration is not None:
                if self.elapsed_time >= self._config.max_duration:
                    await self.stop()
                    break

            # Perform tick
            self._tick(tick_interval)

            # Sleep (respects time scale)
            await self._time_manager.sleep(tick_interval)

    def _tick(self, dt: float) -> dict[str, Any]:
        """
        Perform one simulation tick.

        Args:
            dt: Time step in simulation seconds.

        Returns:
            Current environment state.
        """
        # Update fault injector
        self._fault_injector.update(self.elapsed_time)

        # Update environment (convert to hours for environment model)
        dt_hours = dt / 3600.0
        env_state = self._environment.update(dt_hours)

        # Call tick callbacks
        for callback in self._tick_callbacks:
            try:
                result = callback(self.elapsed_time, env_state)
                if asyncio.iscoroutine(result):
                    asyncio.create_task(result)
            except Exception:
                pass

        return env_state
