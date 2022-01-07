"""Environment simulation for IoT systems."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from iot_sdk.simulation.models.soil import SoilMoistureModel, SoilMoistureConfig
from iot_sdk.simulation.models.temperature import TemperatureModel, TemperatureConfig
from iot_sdk.simulation.models.humidity import HumidityModel, HumidityConfig


class EnvironmentConfig(BaseModel):
    """Configuration for the environment simulation."""

    # Initial time
    initial_hour: float = Field(12.0, ge=0, le=24)

    # Model configurations
    soil: SoilMoistureConfig = Field(default_factory=SoilMoistureConfig)
    temperature: TemperatureConfig = Field(default_factory=TemperatureConfig)
    humidity: HumidityConfig = Field(default_factory=HumidityConfig)

    # Zone support (multiple soil zones)
    num_zones: int = Field(1, ge=1)

    model_config = {"extra": "allow"}


class Environment:
    """
    Unified environment simulation.

    Combines soil moisture, temperature, and humidity models
    with proper interactions between them.

    Supports multiple zones for soil moisture (e.g., different
    areas of a greenhouse or field).
    """

    def __init__(self, config: EnvironmentConfig | dict[str, Any] | None = None) -> None:
        """Initialize the environment."""
        if config is None:
            config = EnvironmentConfig()
        elif isinstance(config, dict):
            config = EnvironmentConfig(**config)

        self._config = config
        self._time_hours = config.initial_hour

        # Initialize models
        self._temperature = TemperatureModel(config.temperature)
        self._humidity = HumidityModel(config.humidity)

        # Initialize soil zones
        self._soil_zones: list[SoilMoistureModel] = []
        for _ in range(config.num_zones):
            self._soil_zones.append(SoilMoistureModel(config.soil))

        # Weather state
        self._is_raining = False
        self._rain_intensity = 0.0  # mm/hour equivalent

    @property
    def time_hours(self) -> float:
        """Get current time of day (0-24)."""
        return self._time_hours

    @property
    def temperature(self) -> float:
        """Get current temperature."""
        return self._temperature.temperature

    @property
    def humidity(self) -> float:
        """Get current humidity."""
        return self._humidity.humidity

    @property
    def is_raining(self) -> bool:
        """Check if it's raining."""
        return self._is_raining

    @property
    def is_daytime(self) -> bool:
        """Check if it's daytime."""
        return self._temperature.is_daytime

    def get_soil_moisture(self, zone: int = 0) -> float:
        """Get soil moisture for a zone."""
        if 0 <= zone < len(self._soil_zones):
            return self._soil_zones[zone].moisture
        raise ValueError(f"Invalid zone: {zone}")

    def get_soil_model(self, zone: int = 0) -> SoilMoistureModel:
        """Get the soil model for a zone (for direct manipulation)."""
        if 0 <= zone < len(self._soil_zones):
            return self._soil_zones[zone]
        raise ValueError(f"Invalid zone: {zone}")

    def start_irrigation(self, zone: int = 0) -> None:
        """Start irrigation in a zone."""
        if 0 <= zone < len(self._soil_zones):
            self._soil_zones[zone].start_irrigation()

    def stop_irrigation(self, zone: int = 0) -> None:
        """Stop irrigation in a zone."""
        if 0 <= zone < len(self._soil_zones):
            self._soil_zones[zone].stop_irrigation()

    def is_irrigating(self, zone: int = 0) -> bool:
        """Check if a zone is being irrigated."""
        if 0 <= zone < len(self._soil_zones):
            return self._soil_zones[zone].is_irrigating
        return False

    def start_rain(self, intensity: float = 5.0) -> None:
        """
        Start rain.

        Args:
            intensity: Rain intensity in mm/hour equivalent.
        """
        self._is_raining = True
        self._rain_intensity = intensity
        self._humidity.set_raining(True)

        # Convert mm/hour to soil moisture %/hour (rough approximation)
        moisture_rate = intensity * 0.5
        for soil in self._soil_zones:
            soil.set_rain(moisture_rate)

    def stop_rain(self) -> None:
        """Stop rain."""
        self._is_raining = False
        self._rain_intensity = 0.0
        self._humidity.set_raining(False)

        for soil in self._soil_zones:
            soil.stop_rain()

    def set_weather(
        self,
        temperature_offset: float = 0.0,
        is_raining: bool = False,
        rain_intensity: float = 5.0,
    ) -> None:
        """
        Set weather conditions.

        Args:
            temperature_offset: Temperature offset from normal (Celsius).
            is_raining: Whether it's raining.
            rain_intensity: Rain intensity if raining.
        """
        self._temperature.set_weather_offset(temperature_offset)

        if is_raining:
            self.start_rain(rain_intensity)
        else:
            self.stop_rain()

    def update(self, dt_hours: float) -> dict[str, Any]:
        """
        Update the environment simulation.

        Args:
            dt_hours: Time step in hours.

        Returns:
            Dictionary with current state.
        """
        # Advance time
        self._time_hours = (self._time_hours + dt_hours) % 24

        # Update temperature first (other models depend on it)
        temp = self._temperature.update(dt_hours, self._time_hours)

        # Update humidity (depends on temperature)
        humidity = self._humidity.update(dt_hours, temp, self._time_hours)

        # Update soil zones (depend on temperature and humidity)
        for soil in self._soil_zones:
            soil.update(dt_hours, temp, humidity)

        return self.get_state()

    def reset(self) -> None:
        """Reset to initial conditions."""
        self._time_hours = self._config.initial_hour
        self._is_raining = False
        self._rain_intensity = 0.0

        self._temperature.reset()
        self._humidity.reset()
        for soil in self._soil_zones:
            soil.reset()

    def get_state(self) -> dict[str, Any]:
        """Get the complete environment state."""
        return {
            "time_hours": self._time_hours,
            "is_daytime": self.is_daytime,
            "temperature": self._temperature.get_state(),
            "humidity": self._humidity.get_state(),
            "soil_zones": [soil.get_state() for soil in self._soil_zones],
            "weather": {
                "is_raining": self._is_raining,
                "rain_intensity": self._rain_intensity,
            },
        }

    def get_sensor_values(self, zone: int = 0) -> dict[str, float]:
        """
        Get values as sensors would read them.

        Args:
            zone: Soil zone to read.

        Returns:
            Dictionary of sensor values.
        """
        return {
            "temperature": self.temperature,
            "humidity": self.humidity,
            "soil_moisture": self.get_soil_moisture(zone),
        }
