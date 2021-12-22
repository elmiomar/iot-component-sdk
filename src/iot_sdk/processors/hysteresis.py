"""Hysteresis controller for actuator control."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.processor import Processor, ProcessorConfig
from iot_sdk.core.message import Message, MessageType, create_actuator_command


class HysteresisConfig(ProcessorConfig):
    """Configuration for hysteresis controller."""

    processor_type: str = "hysteresis"

    # Threshold settings
    low_threshold: float = 30.0  # Turn ON below this
    high_threshold: float = 60.0  # Turn OFF above this

    # Target actuator
    target_actuator: str = ""  # Actuator component ID
    actuator_command_topic: str = ""  # Topic to send commands to

    # Value extraction
    value_key: str = "value"

    # Control settings
    invert: bool = False  # Invert on/off logic


class HysteresisController(Processor):
    """
    Hysteresis controller component.

    Implements bang-bang control with hysteresis for actuator control.
    Commonly used for irrigation control based on soil moisture.

    Example:
        - low_threshold: 30 (turn pump ON when moisture < 30%)
        - high_threshold: 60 (turn pump OFF when moisture > 60%)

    The hysteresis prevents rapid on/off cycling when the value
    hovers around a single threshold.
    """

    component_type = "controller.hysteresis"
    processor_type = "hysteresis"

    def __init__(
        self,
        config: HysteresisConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the hysteresis controller."""
        if isinstance(config, dict):
            config.setdefault("processor_type", "hysteresis")
            config = HysteresisConfig(**config)
        super().__init__(config, broker)

        self._hysteresis_config: HysteresisConfig = config
        self._output_state: bool = False
        self._last_value: float | None = None

    @property
    def hysteresis_config(self) -> HysteresisConfig:
        """Get hysteresis configuration."""
        return self._hysteresis_config

    @property
    def output_state(self) -> bool:
        """Get current output state."""
        return self._output_state

    @property
    def last_value(self) -> float | None:
        """Get last processed value."""
        return self._last_value

    async def _process(self, message: Message) -> Any | None:
        """Process a sensor reading and control actuator."""
        # Only process sensor readings
        if message.type != MessageType.SENSOR_READING:
            return None

        # Extract value
        value = message.payload.get(self._hysteresis_config.value_key)
        if value is None:
            return None

        try:
            value = float(value)
        except (TypeError, ValueError):
            return None

        self._last_value = value
        old_state = self._output_state

        # Apply hysteresis logic
        new_state = self._calculate_output(value)

        # Only send command if state changed
        if new_state != old_state:
            self._output_state = new_state
            await self._send_command(new_state)
            return {
                "state_changed": True,
                "new_state": new_state,
                "value": value,
            }

        return None

    def _calculate_output(self, value: float) -> bool:
        """Calculate the output state based on hysteresis."""
        low = self._hysteresis_config.low_threshold
        high = self._hysteresis_config.high_threshold

        # Standard hysteresis logic:
        # - Turn ON when value drops below low threshold
        # - Turn OFF when value rises above high threshold
        # - Keep current state when between thresholds

        if value < low:
            state = True  # Turn ON
        elif value > high:
            state = False  # Turn OFF
        else:
            state = self._output_state  # Keep current state

        # Apply inversion if configured
        if self._hysteresis_config.invert:
            state = not state

        return state

    async def _send_command(self, state: bool) -> None:
        """Send command to the actuator."""
        if self._broker is None:
            return

        # Determine command topic
        topic = self._hysteresis_config.actuator_command_topic
        if not topic and self._hysteresis_config.target_actuator:
            topic = f"actuators/{self._hysteresis_config.target_actuator}/command"

        if not topic:
            topic = self._hysteresis_config.output_topic

        command = create_actuator_command(
            source=self.id,
            target=self._hysteresis_config.target_actuator or None,
            topic=topic,
            action="set_state",
            state="on" if state else "off",
            parameters={"triggered_by": "hysteresis_controller"},
            require_ack=False,
        )

        await self.publish(command)

    def reset(self) -> None:
        """Reset controller state."""
        self._output_state = False
        self._last_value = None

    def set_thresholds(self, low: float, high: float) -> None:
        """
        Update thresholds at runtime.

        Args:
            low: New low threshold.
            high: New high threshold.
        """
        if low >= high:
            raise ValueError("Low threshold must be less than high threshold")

        self._hysteresis_config.low_threshold = low
        self._hysteresis_config.high_threshold = high

    def get_state(self) -> dict[str, Any]:
        """Get controller state."""
        return {
            "output_state": self._output_state,
            "last_value": self._last_value,
            "low_threshold": self._hysteresis_config.low_threshold,
            "high_threshold": self._hysteresis_config.high_threshold,
        }
