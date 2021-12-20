"""Pump actuator implementation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.actuator import Actuator, ActuatorConfig
from iot_sdk.hal.simulated import SimulatedActuatorConfig


class PumpConfig(ActuatorConfig):
    """Configuration for pump actuators."""

    actuator_type: str = "pump"
    status_topic: str = "actuators/pump/status"
    command_topic: str = "actuators/pump/command"

    # Pump-specific settings
    flow_rate: float = Field(10.0, gt=0)  # Liters per minute
    max_runtime: float | None = Field(None)  # Maximum continuous runtime (seconds)

    # Simulation defaults for pump
    simulation: SimulatedActuatorConfig = Field(
        default_factory=lambda: SimulatedActuatorConfig(
            initial_state=False,
            response_time_ms=500.0,
        )
    )


class Pump(Actuator):
    """
    Pump actuator component.

    Controls irrigation pumps and water pumps.
    Tracks total runtime and water volume dispensed.
    """

    component_type = "actuator.pump"
    actuator_type = "pump"

    def __init__(
        self,
        config: PumpConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the pump."""
        if isinstance(config, dict):
            config.setdefault("actuator_type", "pump")
            config = PumpConfig(**config)
        super().__init__(config, broker)

        self._pump_config: PumpConfig = config
        self._total_runtime: float = 0.0  # Total seconds pump has been on
        self._total_volume: float = 0.0  # Total liters dispensed
        self._current_run_start: float | None = None

        # Set max runtime as auto_off_timeout if specified
        if config.max_runtime is not None:
            self._actuator_config.auto_off_timeout = config.max_runtime

    @property
    def pump_config(self) -> PumpConfig:
        """Get pump configuration."""
        return self._pump_config

    @property
    def flow_rate(self) -> float:
        """Get flow rate in liters per minute."""
        return self._pump_config.flow_rate

    @property
    def total_runtime(self) -> float:
        """Get total runtime in seconds."""
        return self._total_runtime

    @property
    def total_volume(self) -> float:
        """Get total volume dispensed in liters."""
        return self._total_volume

    async def _apply_state(self, state: bool | float | str) -> None:
        """Track runtime and volume when pump state changes."""
        import time

        if state:
            # Pump turned on
            self._current_run_start = time.time()
        else:
            # Pump turned off
            if self._current_run_start is not None:
                runtime = time.time() - self._current_run_start
                self._total_runtime += runtime
                # Calculate volume: flow_rate is L/min, runtime is seconds
                self._total_volume += (self._pump_config.flow_rate / 60.0) * runtime
                self._current_run_start = None

    def reset_stats(self) -> None:
        """Reset runtime and volume statistics."""
        self._total_runtime = 0.0
        self._total_volume = 0.0

    def get_stats(self) -> dict[str, float]:
        """Get pump statistics."""
        return {
            "total_runtime_seconds": self._total_runtime,
            "total_volume_liters": self._total_volume,
            "flow_rate_lpm": self._pump_config.flow_rate,
        }
