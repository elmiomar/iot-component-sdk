"""Temperature sensor implementation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.sensor import Sensor, SensorConfig
from iot_sdk.hal.simulated import SimulatedSensorConfig


class TemperatureSensorConfig(SensorConfig):
    """Configuration for temperature sensors."""

    unit: str = "celsius"
    sensor_type: str = "temperature"
    topic: str = "sensors/temperature"

    # Valid range for temperature
    min_valid: float = -40.0
    max_valid: float = 85.0

    # Simulation defaults for temperature
    simulation: SimulatedSensorConfig = Field(
        default_factory=lambda: SimulatedSensorConfig(
            base_value=22.0,
            noise_stddev=0.5,
            min_value=-40.0,
            max_value=85.0,
        )
    )


class TemperatureSensor(Sensor):
    """
    Temperature sensor component.

    Reads temperature in Celsius (or Fahrenheit if configured).
    Supports DHT, DS18B20, and other temperature sensors in hardware mode.
    """

    component_type = "sensor.temperature"
    sensor_type = "temperature"

    def __init__(
        self,
        config: TemperatureSensorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the temperature sensor."""
        if isinstance(config, dict):
            # Set defaults for temperature sensor
            config.setdefault("unit", "celsius")
            config.setdefault("sensor_type", "temperature")
            config = TemperatureSensorConfig(**config)
        super().__init__(config, broker)

    def _assess_quality(self, value: float) -> str:
        """Assess temperature reading quality."""
        # Check for physically impossible values
        if value < -273.15:  # Absolute zero
            return "invalid"

        # Check configured range
        quality = super()._assess_quality(value)

        # Additional temperature-specific checks
        if quality == "good":
            # Check for suspicious stability (might indicate stuck sensor)
            if self._last_value is not None:
                if abs(value - self._last_value) < 0.001:
                    # Exactly the same value might be suspicious
                    pass  # Could track consecutive identical readings

        return quality

    def to_fahrenheit(self, celsius: float) -> float:
        """Convert Celsius to Fahrenheit."""
        return celsius * 9 / 5 + 32

    def to_celsius(self, fahrenheit: float) -> float:
        """Convert Fahrenheit to Celsius."""
        return (fahrenheit - 32) * 5 / 9
