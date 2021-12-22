"""Threshold processor for alert generation."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from iot_sdk.components.processor import Processor, ProcessorConfig
from iot_sdk.core.message import Message, MessageType, create_alert


class ThresholdConfig(ProcessorConfig):
    """Configuration for threshold processor."""

    processor_type: str = "threshold"

    # Threshold settings
    threshold: float = 50.0
    comparison: str = "below"  # "below", "above", "equal", "not_equal"

    # Alert settings
    alert_type: str = "threshold"
    severity: str = "warning"  # info, warning, error, critical

    # Hysteresis to prevent flapping
    hysteresis: float = 0.0  # Dead band around threshold

    # Value extraction
    value_key: str = "value"  # Key in payload to extract value from


class ThresholdProcessor(Processor):
    """
    Threshold processor component.

    Monitors sensor values and generates alerts when thresholds
    are crossed. Supports hysteresis to prevent rapid toggling.
    """

    component_type = "processor.threshold"
    processor_type = "threshold"

    def __init__(
        self,
        config: ThresholdConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the threshold processor."""
        if isinstance(config, dict):
            config.setdefault("processor_type", "threshold")
            config = ThresholdConfig(**config)
        super().__init__(config, broker)

        self._threshold_config: ThresholdConfig = config
        self._alert_active = False
        self._alert_id: str | None = None
        self._last_value: float | None = None

    @property
    def threshold_config(self) -> ThresholdConfig:
        """Get threshold configuration."""
        return self._threshold_config

    @property
    def alert_active(self) -> bool:
        """Check if alert is currently active."""
        return self._alert_active

    async def _process(self, message: Message) -> Any | None:
        """Process a sensor reading and check threshold."""
        # Only process sensor readings
        if message.type != MessageType.SENSOR_READING:
            return None

        # Extract value
        value = message.payload.get(self._threshold_config.value_key)
        if value is None:
            return None

        try:
            value = float(value)
        except (TypeError, ValueError):
            return None

        self._last_value = value

        # Check threshold
        threshold_crossed = self._check_threshold(value)

        # Handle state transitions
        if threshold_crossed and not self._alert_active:
            # Trigger alert
            await self._trigger_alert(value, message)
            return {"alert": "triggered", "value": value}

        elif not threshold_crossed and self._alert_active:
            # Clear alert (with hysteresis check)
            if self._should_clear_alert(value):
                await self._clear_alert(value, message)
                return {"alert": "cleared", "value": value}

        return None

    def _check_threshold(self, value: float) -> bool:
        """Check if threshold is crossed."""
        threshold = self._threshold_config.threshold
        comparison = self._threshold_config.comparison

        if comparison == "below":
            return value < threshold
        elif comparison == "above":
            return value > threshold
        elif comparison == "equal":
            return abs(value - threshold) < 0.001
        elif comparison == "not_equal":
            return abs(value - threshold) >= 0.001
        else:
            return False

    def _should_clear_alert(self, value: float) -> bool:
        """Check if alert should be cleared (with hysteresis)."""
        threshold = self._threshold_config.threshold
        hysteresis = self._threshold_config.hysteresis
        comparison = self._threshold_config.comparison

        if hysteresis == 0:
            return True

        # Apply hysteresis in opposite direction
        if comparison == "below":
            return value >= threshold + hysteresis
        elif comparison == "above":
            return value <= threshold - hysteresis
        else:
            return True

    async def _trigger_alert(self, value: float, source_message: Message) -> None:
        """Trigger an alert."""
        import uuid

        self._alert_active = True
        self._alert_id = str(uuid.uuid4())

        alert_message = create_alert(
            source=self.id,
            alert_id=self._alert_id,
            alert_type=self._threshold_config.alert_type,
            severity=self._threshold_config.severity,
            message=f"Threshold crossed: {value} is {self._threshold_config.comparison} {self._threshold_config.threshold}",
            triggered=True,
            threshold=self._threshold_config.threshold,
            current_value=value,
            details={
                "comparison": self._threshold_config.comparison,
                "source_component": source_message.source,
            },
        )

        await self.publish(alert_message)

    async def _clear_alert(self, value: float, source_message: Message) -> None:
        """Clear an active alert."""
        if self._alert_id is None:
            return

        self._alert_active = False

        alert_message = create_alert(
            source=self.id,
            alert_id=self._alert_id,
            alert_type=self._threshold_config.alert_type,
            severity="info",
            message=f"Threshold recovered: {value}",
            triggered=False,
            threshold=self._threshold_config.threshold,
            current_value=value,
        )

        await self.publish(alert_message)
        self._alert_id = None

    def reset(self) -> None:
        """Reset alert state."""
        self._alert_active = False
        self._alert_id = None
        self._last_value = None
