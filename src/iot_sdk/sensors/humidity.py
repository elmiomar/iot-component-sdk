"""Humidity sensor implementation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.sensor import Sensor, SensorConfig
from iot_sdk.hal.simulated import SimulatedSensorConfig


class HumiditySensorConfig(SensorConfig):
    """Configuration for humidity sensors."""

    unit: str = "percent"
    sensor_type: str = "humidity"
    topic: str = "sensors/humidity"

    # Valid range for humidity (0-100%)
    min_valid: float = 0.0
    max_valid: float = 100.0

    # Simulation defaults for humidity
    simulation: SimulatedSensorConfig = Field(
        default_factory=lambda: SimulatedSensorConfig(
            base_value=50.0,
            noise_stddev=2.0,
            min_value=0.0,
            max_value=100.0,
        )
    )


class HumiditySensor(Sensor):
    """
    Humidity sensor component.

    Reads relative humidity as a percentage (0-100%).
    Supports DHT, BME280, and other humidity sensors in hardware mode.
    """

    component_type = "sensor.humidity"
    sensor_type = "humidity"

    def __init__(
        self,
        config: HumiditySensorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the humidity sensor."""
        if isinstance(config, dict):
            config.setdefault("unit", "percent")
            config.setdefault("sensor_type", "humidity")
            config = HumiditySensorConfig(**config)
        super().__init__(config, broker)

    def _assess_quality(self, value: float) -> str:
        """Assess humidity reading quality."""
        # Humidity must be 0-100%
        if value < 0 or value > 100:
            return "out_of_range"

        return super()._assess_quality(value)

    @property
    def humidity_status(self) -> str:
        """Get human-readable humidity status."""
        if self._last_value is None:
            return "unknown"

        value = self._last_value
        if value < 30:
            return "dry"
        elif value < 50:
            return "comfortable"
        elif value < 70:
            return "humid"
        else:
            return "very_humid"
