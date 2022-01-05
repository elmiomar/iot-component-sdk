"""Temperature model for environment simulation."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field


class TemperatureConfig(BaseModel):
    """Configuration for temperature model."""

    # Base temperatures
    base_temperature: float = Field(20.0)  # Average temperature in Celsius
    daily_amplitude: float = Field(8.0, ge=0)  # Day/night variation

    # Time settings (for diurnal cycle)
    peak_hour: float = Field(14.0, ge=0, le=24)  # Hour of peak temperature
    sunrise_hour: float = Field(6.0, ge=0, le=24)
    sunset_hour: float = Field(20.0, ge=0, le=24)

    # Greenhouse effect
    greenhouse_enabled: bool = False
    greenhouse_gain: float = Field(5.0, ge=0)  # Extra degrees when enclosed

    # Weather variation
    weather_variation: float = Field(2.0, ge=0)  # Random daily variation

    model_config = {"extra": "allow"}


class TemperatureModel:
    """
    Physical model for temperature dynamics.

    Models:
    - Diurnal (day/night) temperature cycle
    - Greenhouse effect
    - Weather-based variation
    - External heating/cooling effects
    """

    def __init__(self, config: TemperatureConfig | dict[str, Any] | None = None) -> None:
        """Initialize the temperature model."""
        if config is None:
            config = TemperatureConfig()
        elif isinstance(config, dict):
            config = TemperatureConfig(**config)

        self._config = config
        self._current_temp = config.base_temperature
        self._weather_offset = 0.0  # Current weather-based offset
        self._external_heat = 0.0  # External heating (positive) or cooling (negative)
        self._time_hours = 12.0  # Start at noon

    @property
    def temperature(self) -> float:
        """Get current temperature in Celsius."""
        return self._current_temp

    @temperature.setter
    def temperature(self, value: float) -> None:
        """Set temperature directly (for manual override)."""
        self._current_temp = value

    @property
    def is_daytime(self) -> bool:
        """Check if it's currently daytime."""
        return self._config.sunrise_hour <= self._time_hours < self._config.sunset_hour

    def set_weather_offset(self, offset: float) -> None:
        """
        Set a weather-based temperature offset.

        Args:
            offset: Temperature offset in Celsius (positive = warmer day).
        """
        self._weather_offset = offset

    def set_external_heat(self, heat: float) -> None:
        """
        Set external heating/cooling effect.

        Args:
            heat: Temperature effect in Celsius (positive = heating).
        """
        self._external_heat = heat

    def calculate_diurnal_temperature(self, hour: float) -> float:
        """
        Calculate temperature based on time of day.

        Uses a sinusoidal model with peak at configured peak_hour.

        Args:
            hour: Hour of day (0-24).

        Returns:
            Temperature in Celsius.
        """
        # Normalize hour to 0-24
        hour = hour % 24

        # Calculate phase (peak at peak_hour)
        # Temperature follows a cosine curve offset to peak at peak_hour
        phase = (hour - self._config.peak_hour) * (2 * math.pi / 24)
        diurnal = self._config.daily_amplitude * math.cos(phase)

        return self._config.base_temperature + diurnal

    def update(self, dt_hours: float, time_hours: float | None = None) -> float:
        """
        Update temperature based on time.

        Args:
            dt_hours: Time elapsed in hours.
            time_hours: Current hour of day (0-24). If None, advances internal time.

        Returns:
            New temperature in Celsius.
        """
        # Update internal time
        if time_hours is not None:
            self._time_hours = time_hours % 24
        else:
            self._time_hours = (self._time_hours + dt_hours) % 24

        # Base diurnal temperature
        base_temp = self.calculate_diurnal_temperature(self._time_hours)

        # Apply weather offset
        base_temp += self._weather_offset

        # Apply greenhouse effect
        if self._config.greenhouse_enabled and self.is_daytime:
            # Greenhouse effect stronger during day
            greenhouse_factor = math.sin(
                (self._time_hours - self._config.sunrise_hour)
                / (self._config.sunset_hour - self._config.sunrise_hour)
                * math.pi
            )
            greenhouse_factor = max(0, greenhouse_factor)
            base_temp += self._config.greenhouse_gain * greenhouse_factor

        # Apply external heat
        base_temp += self._external_heat

        # Smooth transition to new temperature (thermal inertia)
        # Temperature changes gradually, not instantly
        thermal_inertia = 0.3  # How quickly temperature changes (0-1)
        self._current_temp += (base_temp - self._current_temp) * min(1.0, thermal_inertia * dt_hours)

        return self._current_temp

    def reset(self) -> None:
        """Reset to initial conditions."""
        self._current_temp = self._config.base_temperature
        self._weather_offset = 0.0
        self._external_heat = 0.0
        self._time_hours = 12.0

    def get_state(self) -> dict[str, Any]:
        """Get the current state as a dictionary."""
        return {
            "temperature": self._current_temp,
            "time_hours": self._time_hours,
            "is_daytime": self.is_daytime,
            "weather_offset": self._weather_offset,
            "external_heat": self._external_heat,
        }
