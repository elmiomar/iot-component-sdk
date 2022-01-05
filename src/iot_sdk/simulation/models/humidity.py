"""Humidity model for environment simulation."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field


class HumidityConfig(BaseModel):
    """Configuration for humidity model."""

    # Base humidity
    base_humidity: float = Field(60.0, ge=0, le=100)  # Average RH percentage

    # Relationship with temperature
    # Humidity tends to be inversely related to temperature
    temp_coefficient: float = Field(-1.5)  # Change in RH per °C from base

    # Diurnal variation
    daily_amplitude: float = Field(15.0, ge=0)  # Day/night variation
    peak_hour: float = Field(5.0, ge=0, le=24)  # Hour of peak humidity (early morning)

    # Weather effects
    rain_humidity_boost: float = Field(20.0, ge=0)  # Extra humidity during rain

    # Greenhouse effect
    greenhouse_humidity_gain: float = Field(10.0, ge=0)  # Extra humidity in greenhouse

    model_config = {"extra": "allow"}


class HumidityModel:
    """
    Physical model for humidity dynamics.

    Models:
    - Diurnal humidity cycle (inverse of temperature)
    - Temperature-humidity relationship
    - Rain effects
    - Greenhouse effects
    """

    def __init__(self, config: HumidityConfig | dict[str, Any] | None = None) -> None:
        """Initialize the humidity model."""
        if config is None:
            config = HumidityConfig()
        elif isinstance(config, dict):
            config = HumidityConfig(**config)

        self._config = config
        self._current_humidity = config.base_humidity
        self._is_raining = False
        self._is_greenhouse = False
        self._time_hours = 12.0
        self._reference_temp = 20.0  # Reference temperature for base humidity

    @property
    def humidity(self) -> float:
        """Get current relative humidity percentage."""
        return self._current_humidity

    @humidity.setter
    def humidity(self, value: float) -> None:
        """Set humidity (clamped to 0-100)."""
        self._current_humidity = max(0.0, min(100.0, value))

    @property
    def is_comfortable(self) -> bool:
        """Check if humidity is in comfortable range (30-60%)."""
        return 30 <= self._current_humidity <= 60

    @property
    def humidity_status(self) -> str:
        """Get human-readable humidity status."""
        if self._current_humidity < 30:
            return "dry"
        elif self._current_humidity < 50:
            return "comfortable"
        elif self._current_humidity < 70:
            return "humid"
        else:
            return "very_humid"

    def set_raining(self, is_raining: bool) -> None:
        """Set rain state."""
        self._is_raining = is_raining

    def set_greenhouse(self, is_greenhouse: bool) -> None:
        """Set greenhouse state."""
        self._is_greenhouse = is_greenhouse

    def calculate_diurnal_humidity(self, hour: float) -> float:
        """
        Calculate humidity based on time of day.

        Humidity is typically highest in early morning and lowest in afternoon.

        Args:
            hour: Hour of day (0-24).

        Returns:
            Humidity contribution from diurnal cycle.
        """
        hour = hour % 24
        phase = (hour - self._config.peak_hour) * (2 * math.pi / 24)
        return self._config.daily_amplitude * math.cos(phase)

    def calculate_temp_effect(self, temperature: float) -> float:
        """
        Calculate humidity change due to temperature.

        Warmer air can hold more moisture, so relative humidity drops.

        Args:
            temperature: Current temperature in Celsius.

        Returns:
            Humidity change due to temperature.
        """
        temp_diff = temperature - self._reference_temp
        return self._config.temp_coefficient * temp_diff

    def update(
        self,
        dt_hours: float,
        temperature: float = 20.0,
        time_hours: float | None = None,
    ) -> float:
        """
        Update humidity based on conditions.

        Args:
            dt_hours: Time elapsed in hours.
            temperature: Current temperature in Celsius.
            time_hours: Current hour of day (0-24).

        Returns:
            New humidity percentage.
        """
        # Update internal time
        if time_hours is not None:
            self._time_hours = time_hours % 24
        else:
            self._time_hours = (self._time_hours + dt_hours) % 24

        # Base humidity with diurnal variation
        target_humidity = self._config.base_humidity
        target_humidity += self.calculate_diurnal_humidity(self._time_hours)

        # Temperature effect
        target_humidity += self.calculate_temp_effect(temperature)

        # Rain effect
        if self._is_raining:
            target_humidity += self._config.rain_humidity_boost

        # Greenhouse effect
        if self._is_greenhouse:
            target_humidity += self._config.greenhouse_humidity_gain

        # Clamp to valid range
        target_humidity = max(0.0, min(100.0, target_humidity))

        # Smooth transition (humidity changes gradually)
        humidity_inertia = 0.5
        self._current_humidity += (
            (target_humidity - self._current_humidity) * min(1.0, humidity_inertia * dt_hours)
        )

        # Final clamp
        self._current_humidity = max(0.0, min(100.0, self._current_humidity))

        return self._current_humidity

    def reset(self) -> None:
        """Reset to initial conditions."""
        self._current_humidity = self._config.base_humidity
        self._is_raining = False
        self._is_greenhouse = False
        self._time_hours = 12.0

    def get_state(self) -> dict[str, Any]:
        """Get the current state as a dictionary."""
        return {
            "humidity": self._current_humidity,
            "status": self.humidity_status,
            "is_raining": self._is_raining,
            "is_greenhouse": self._is_greenhouse,
            "time_hours": self._time_hours,
        }
