"""Soil moisture model for agriculture simulation."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field


class SoilMoistureConfig(BaseModel):
    """Configuration for soil moisture model."""

    # Initial conditions
    initial_moisture: float = Field(50.0, ge=0, le=100)  # Percentage

    # Soil properties
    field_capacity: float = Field(80.0, ge=0, le=100)  # Max water soil can hold
    wilting_point: float = Field(20.0, ge=0, le=100)  # Min before plant stress
    drainage_rate: float = Field(0.5, ge=0)  # % per hour above field capacity

    # Evaporation parameters
    base_evaporation_rate: float = Field(0.1, ge=0)  # % per hour at 20°C, 50% humidity
    temp_evap_coefficient: float = Field(0.02, ge=0)  # Increase per °C above 20
    humidity_evap_coefficient: float = Field(0.01, ge=0)  # Decrease per % humidity above 50

    # Irrigation parameters
    irrigation_rate: float = Field(5.0, ge=0)  # % per minute when pump is on

    # Plant uptake (if plants are present)
    plant_uptake_rate: float = Field(0.05, ge=0)  # % per hour

    model_config = {"extra": "allow"}


class SoilMoistureModel:
    """
    Physical model for soil moisture dynamics.

    Models:
    - Evaporation (temperature and humidity dependent)
    - Drainage (when above field capacity)
    - Irrigation (when pump is on)
    - Plant water uptake
    - Rain events
    """

    def __init__(self, config: SoilMoistureConfig | dict[str, Any] | None = None) -> None:
        """Initialize the soil moisture model."""
        if config is None:
            config = SoilMoistureConfig()
        elif isinstance(config, dict):
            config = SoilMoistureConfig(**config)

        self._config = config
        self._moisture = config.initial_moisture
        self._irrigating = False
        self._rain_rate = 0.0  # % per hour

    @property
    def moisture(self) -> float:
        """Get current soil moisture percentage."""
        return self._moisture

    @moisture.setter
    def moisture(self, value: float) -> None:
        """Set soil moisture (clamped to 0-100)."""
        self._moisture = max(0.0, min(100.0, value))

    @property
    def is_irrigating(self) -> bool:
        """Check if irrigation is active."""
        return self._irrigating

    @property
    def is_dry(self) -> bool:
        """Check if soil is below wilting point."""
        return self._moisture < self._config.wilting_point

    @property
    def is_saturated(self) -> bool:
        """Check if soil is above field capacity."""
        return self._moisture > self._config.field_capacity

    @property
    def moisture_status(self) -> str:
        """Get human-readable moisture status."""
        if self._moisture < self._config.wilting_point:
            return "dry"
        elif self._moisture < self._config.wilting_point + 10:
            return "low"
        elif self._moisture < self._config.field_capacity - 10:
            return "optimal"
        elif self._moisture < self._config.field_capacity:
            return "high"
        else:
            return "saturated"

    def start_irrigation(self) -> None:
        """Start irrigation."""
        self._irrigating = True

    def stop_irrigation(self) -> None:
        """Stop irrigation."""
        self._irrigating = False

    def set_rain(self, rate: float) -> None:
        """
        Set rain rate.

        Args:
            rate: Rain rate in % moisture per hour.
        """
        self._rain_rate = max(0.0, rate)

    def stop_rain(self) -> None:
        """Stop rain."""
        self._rain_rate = 0.0

    def calculate_evaporation_rate(
        self,
        temperature: float,
        humidity: float,
    ) -> float:
        """
        Calculate evaporation rate based on conditions.

        Args:
            temperature: Temperature in Celsius.
            humidity: Relative humidity percentage.

        Returns:
            Evaporation rate in % per hour.
        """
        base_rate = self._config.base_evaporation_rate

        # Temperature effect (more evaporation when hotter)
        temp_factor = 1.0 + self._config.temp_evap_coefficient * (temperature - 20.0)
        temp_factor = max(0.0, temp_factor)  # Can't be negative

        # Humidity effect (less evaporation when humid)
        humidity_factor = 1.0 - self._config.humidity_evap_coefficient * (humidity - 50.0)
        humidity_factor = max(0.1, humidity_factor)  # Minimum 10% evaporation

        # Soil moisture effect (less evaporation when dry)
        moisture_factor = self._moisture / 100.0

        return base_rate * temp_factor * humidity_factor * moisture_factor

    def update(
        self,
        dt_hours: float,
        temperature: float = 20.0,
        humidity: float = 50.0,
    ) -> float:
        """
        Update soil moisture based on time elapsed.

        Args:
            dt_hours: Time elapsed in hours.
            temperature: Current temperature in Celsius.
            humidity: Current relative humidity percentage.

        Returns:
            New soil moisture percentage.
        """
        # Evaporation
        evap_rate = self.calculate_evaporation_rate(temperature, humidity)
        self._moisture -= evap_rate * dt_hours

        # Plant uptake
        self._moisture -= self._config.plant_uptake_rate * dt_hours

        # Drainage (if above field capacity)
        if self._moisture > self._config.field_capacity:
            excess = self._moisture - self._config.field_capacity
            drainage = min(excess, self._config.drainage_rate * dt_hours)
            self._moisture -= drainage

        # Irrigation
        if self._irrigating:
            # Convert irrigation rate from per-minute to per-hour
            irrigation_per_hour = self._config.irrigation_rate * 60
            self._moisture += irrigation_per_hour * dt_hours

        # Rain
        if self._rain_rate > 0:
            self._moisture += self._rain_rate * dt_hours

        # Clamp to valid range
        self._moisture = max(0.0, min(100.0, self._moisture))

        return self._moisture

    def reset(self) -> None:
        """Reset to initial conditions."""
        self._moisture = self._config.initial_moisture
        self._irrigating = False
        self._rain_rate = 0.0

    def get_state(self) -> dict[str, Any]:
        """Get the current state as a dictionary."""
        return {
            "moisture": self._moisture,
            "status": self.moisture_status,
            "is_irrigating": self._irrigating,
            "is_dry": self.is_dry,
            "is_saturated": self.is_saturated,
            "rain_rate": self._rain_rate,
        }
