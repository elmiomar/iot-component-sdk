"""Sensor base class with simulation support."""

from __future__ import annotations

import asyncio
from abc import abstractmethod
from typing import Any

from pydantic import Field

from iot_sdk.core.component import Component, ComponentConfig
from iot_sdk.core.message import Message, MessageType, create_sensor_reading
from iot_sdk.hal.backend import SensorBackend, BackendType
from iot_sdk.hal.mock import MockSensorBackend
from iot_sdk.hal.simulated import SimulatedSensorBackend, SimulatedSensorConfig


class SensorConfig(ComponentConfig):
    """Configuration for sensors."""

    # Reading settings
    interval: float = Field(60.0, gt=0)  # Seconds between readings
    topic: str = "sensors/reading"

    # Value settings
    unit: str = "unit"
    sensor_type: str = "generic"

    # Quality thresholds
    min_valid: float | None = None
    max_valid: float | None = None

    # Simulation settings
    simulation: SimulatedSensorConfig = Field(default_factory=SimulatedSensorConfig)

    # Location metadata
    zone: int = 0
    location: dict[str, str] = Field(default_factory=dict)


class Sensor(Component):
    """
    Base class for sensor components.

    Sensors periodically read values from their backend and publish
    them as messages. Supports mock, simulated, and hardware backends.

    Subclasses should:
    - Set `component_type` and `sensor_type`
    - Override `_create_backend` for custom backend creation
    - Override `_assess_quality` for custom quality assessment
    """

    component_type = "sensor"
    sensor_type = "generic"

    def __init__(
        self,
        config: SensorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the sensor."""
        if isinstance(config, dict):
            config = SensorConfig(**config)
        super().__init__(config, broker)

        self._sensor_config: SensorConfig = config
        self._reading_task: asyncio.Task[None] | None = None
        self._last_value: float | None = None
        self._last_quality: str = "unknown"

        # External value source (for simulation engine integration)
        self._external_value_source: Any | None = None

    @property
    def sensor_config(self) -> SensorConfig:
        """Get the sensor configuration."""
        return self._sensor_config

    @property
    def last_value(self) -> float | None:
        """Get the last read value."""
        return self._last_value

    @property
    def last_quality(self) -> str:
        """Get the quality of the last reading."""
        return self._last_quality

    @property
    def unit(self) -> str:
        """Get the sensor unit."""
        return self._sensor_config.unit

    def set_external_value_source(self, source: Any) -> None:
        """
        Set an external value source (e.g., simulation engine).

        The source should have a `get_sensor_value(sensor_id, zone)` method.
        """
        self._external_value_source = source

    async def _do_start(self) -> None:
        """Start the sensor."""
        # Create backend if not already set
        if self._backend is None:
            self._backend = self._create_backend()

        # Initialize backend
        if self._backend is not None:
            await self._backend.initialize()

        # Start reading loop
        self._reading_task = asyncio.create_task(self._reading_loop())

    async def _do_stop(self) -> None:
        """Stop the sensor."""
        # Stop reading loop
        if self._reading_task is not None:
            self._reading_task.cancel()
            try:
                await self._reading_task
            except asyncio.CancelledError:
                pass
            self._reading_task = None

    def _create_backend(self) -> SensorBackend:
        """
        Create the sensor backend based on configuration.

        Override in subclasses for custom backend creation.
        """
        backend_type = self._sensor_config.backend

        if backend_type == "mock":
            return MockSensorBackend({
                "value": self._sensor_config.simulation.base_value,
            })
        elif backend_type == "simulated":
            return SimulatedSensorBackend(self._sensor_config.simulation)
        elif backend_type == "hardware":
            return self._create_hardware_backend()
        else:
            # Default to simulated
            return SimulatedSensorBackend(self._sensor_config.simulation)

    def _create_hardware_backend(self) -> SensorBackend:
        """
        Create the hardware backend.

        Override in subclasses for specific hardware.
        """
        raise NotImplementedError(
            f"Hardware backend not implemented for {self.__class__.__name__}"
        )

    async def _reading_loop(self) -> None:
        """Background task that periodically reads the sensor."""
        while True:
            try:
                await self._take_reading()
                await asyncio.sleep(self._sensor_config.interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                # Log error but continue
                self._error_count += 1
                self._last_error = str(e)
                await asyncio.sleep(self._sensor_config.interval)

    async def _take_reading(self) -> float | None:
        """Take a single reading and publish it."""
        try:
            value = await self._read_value()
            if value is not None:
                quality = self._assess_quality(value)
                self._last_value = value
                self._last_quality = quality
                await self._publish_reading(value, quality)
                return value
        except Exception as e:
            self._error_count += 1
            self._last_error = str(e)
            self._last_quality = "error"
            await self._publish_error(str(e))
        return None

    async def _read_value(self) -> float | None:
        """
        Read the sensor value.

        Checks external source first, then falls back to backend.
        """
        # Check external source (simulation engine)
        if self._external_value_source is not None:
            try:
                result = self._external_value_source.get_sensor_value(
                    self.id, self._sensor_config.zone
                )
                if result.get("should_fail"):
                    raise IOError("Simulated sensor failure")
                return result.get("value")
            except AttributeError:
                pass

        # Fall back to backend
        if self._backend is not None and isinstance(self._backend, SensorBackend):
            return await self._backend.read()

        return None

    def _assess_quality(self, value: float) -> str:
        """
        Assess the quality of a reading.

        Override in subclasses for custom quality assessment.
        """
        min_valid = self._sensor_config.min_valid
        max_valid = self._sensor_config.max_valid

        if min_valid is not None and value < min_valid:
            return "out_of_range_low"
        if max_valid is not None and value > max_valid:
            return "out_of_range_high"

        return "good"

    async def _publish_reading(self, value: float, quality: str) -> None:
        """Publish a sensor reading message."""
        if self._broker is None:
            return

        message = create_sensor_reading(
            source=self.id,
            topic=self._sensor_config.topic,
            value=value,
            unit=self._sensor_config.unit,
            sensor_type=self.sensor_type,
            quality=quality,
            location=self._sensor_config.location or {"zone": str(self._sensor_config.zone)},
        )

        await self.publish(message)

    async def _publish_error(self, error: str) -> None:
        """Publish a sensor error message."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.SYSTEM_ERROR,
            source=self.id,
            topic=f"sensors/error/{self.id}",
            payload={
                "error": error,
                "sensor_type": self.sensor_type,
            },
        )

        await self.publish(message)

    def _get_capabilities(self) -> list[str]:
        """Get sensor capabilities."""
        return ["read"]

    def _get_publish_topics(self) -> list[str]:
        """Get topics this sensor publishes to."""
        return [self._sensor_config.topic]

    async def read(self) -> float | None:
        """
        Manually trigger a reading.

        Returns the value without publishing (for direct use).
        """
        return await self._read_value()
