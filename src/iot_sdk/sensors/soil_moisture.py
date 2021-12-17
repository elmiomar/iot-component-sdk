"""Soil moisture sensor implementation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.sensor import Sensor, SensorConfig
from iot_sdk.hal.simulated import SimulatedSensorConfig


class SoilMoistureSensorConfig(SensorConfig):
    """Configuration for soil moisture sensors."""

    unit: str = "percent"
    sensor_type: str = "soil_moisture"
    topic: str = "sensors/soil"

    # Valid range for soil moisture (0-100%)
    min_valid: float = 0.0
    max_valid: float = 100.0

    # Thresholds for status
    dry_threshold: float = 30.0
    wet_threshold: float = 70.0

    # Simulation defaults for soil moisture
    simulation: SimulatedSensorConfig = Field(
        default_factory=lambda: SimulatedSensorConfig(
            base_value=50.0,
            noise_stddev=2.0,
            min_value=0.0,
            max_value=100.0,
        )
    )


class SoilMoistureSensor(Sensor):
    """
    Soil moisture sensor component.

    Reads soil moisture as a percentage (0-100%).
    Supports capacitive and resistive sensors in hardware mode.
    """

    component_type = "sensor.soil_moisture"
    sensor_type = "soil_moisture"

    def __init__(
        self,
        config: SoilMoistureSensorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the soil moisture sensor."""
        if isinstance(config, dict):
            config.setdefault("unit", "percent")
            config.setdefault("sensor_type", "soil_moisture")
            config = SoilMoistureSensorConfig(**config)
        super().__init__(config, broker)

        self._soil_config: SoilMoistureSensorConfig = config

    def _assess_quality(self, value: float) -> str:
        """Assess soil moisture reading quality."""
        # Must be 0-100%
        if value < 0 or value > 100:
            return "out_of_range"

        return super()._assess_quality(value)

    @property
    def moisture_status(self) -> str:
        """Get human-readable moisture status."""
        if self._last_value is None:
            return "unknown"

        value = self._last_value
        if value < self._soil_config.dry_threshold:
            return "dry"
        elif value < self._soil_config.wet_threshold:
            return "optimal"
        else:
            return "wet"

    @property
    def needs_water(self) -> bool:
        """Check if soil needs watering."""
        if self._last_value is None:
            return False
        return self._last_value < self._soil_config.dry_threshold

    @property
    def is_saturated(self) -> bool:
        """Check if soil is saturated."""
        if self._last_value is None:
            return False
        return self._last_value > self._soil_config.wet_threshold
