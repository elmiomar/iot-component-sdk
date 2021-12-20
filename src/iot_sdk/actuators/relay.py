"""Relay actuator implementation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.actuator import Actuator, ActuatorConfig
from iot_sdk.hal.simulated import SimulatedActuatorConfig


class RelayConfig(ActuatorConfig):
    """Configuration for relay actuators."""

    actuator_type: str = "relay"
    status_topic: str = "actuators/relay/status"
    command_topic: str = "actuators/relay/command"

    # Relay-specific settings
    normally_open: bool = True  # NO relay (True) or NC relay (False)
    invert_logic: bool = False  # Invert on/off logic

    # Simulation defaults for relay
    simulation: SimulatedActuatorConfig = Field(
        default_factory=lambda: SimulatedActuatorConfig(
            initial_state=False,
            response_time_ms=50.0,  # Relays are fast
        )
    )


class Relay(Actuator):
    """
    Relay actuator component.

    Controls electrical relays for switching loads.
    Supports both normally-open (NO) and normally-closed (NC) configurations.
    """

    component_type = "actuator.relay"
    actuator_type = "relay"

    def __init__(
        self,
        config: RelayConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the relay."""
        if isinstance(config, dict):
            config.setdefault("actuator_type", "relay")
            config = RelayConfig(**config)
        super().__init__(config, broker)

        self._relay_config: RelayConfig = config
        self._cycle_count = 0  # Number of on/off cycles

    @property
    def relay_config(self) -> RelayConfig:
        """Get relay configuration."""
        return self._relay_config

    @property
    def cycle_count(self) -> int:
        """Get the number of switching cycles."""
        return self._cycle_count

    @property
    def contact_state(self) -> str:
        """Get the physical contact state (open/closed)."""
        is_on = bool(self._current_state)

        # Apply logic inversion
        if self._relay_config.invert_logic:
            is_on = not is_on

        # Apply NO/NC configuration
        if self._relay_config.normally_open:
            # NO relay: energized = closed, de-energized = open
            return "closed" if is_on else "open"
        else:
            # NC relay: energized = open, de-energized = closed
            return "open" if is_on else "closed"

    @property
    def is_energized(self) -> bool:
        """Check if relay coil is energized."""
        return bool(self._current_state)

    async def _apply_state(self, state: bool | float | str) -> None:
        """Track cycles when relay state changes."""
        # Count transitions to "on" state
        if state and not self._current_state:
            self._cycle_count += 1

    def reset_cycle_count(self) -> None:
        """Reset the cycle counter."""
        self._cycle_count = 0

    def get_stats(self) -> dict[str, Any]:
        """Get relay statistics."""
        return {
            "cycle_count": self._cycle_count,
            "contact_state": self.contact_state,
            "is_energized": self.is_energized,
            "normally_open": self._relay_config.normally_open,
        }
