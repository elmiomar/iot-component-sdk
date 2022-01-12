"""Fault injection framework for testing."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


class FaultType(str, Enum):
    """Types of faults that can be injected."""

    # Sensor faults
    SENSOR_STUCK = "sensor_stuck"  # Sensor returns same value
    SENSOR_NOISE = "sensor_noise"  # Excessive noise
    SENSOR_DRIFT = "sensor_drift"  # Gradual drift from true value
    SENSOR_OFFSET = "sensor_offset"  # Constant offset
    SENSOR_FAILURE = "sensor_failure"  # Complete failure (raises error)
    SENSOR_INTERMITTENT = "sensor_intermittent"  # Random failures

    # Actuator faults
    ACTUATOR_STUCK_ON = "actuator_stuck_on"
    ACTUATOR_STUCK_OFF = "actuator_stuck_off"
    ACTUATOR_SLOW = "actuator_slow"  # Slow response
    ACTUATOR_FAILURE = "actuator_failure"
    ACTUATOR_INTERMITTENT = "actuator_intermittent"

    # Communication faults
    MESSAGE_DELAY = "message_delay"
    MESSAGE_LOSS = "message_loss"
    MESSAGE_DUPLICATE = "message_duplicate"
    MESSAGE_CORRUPT = "message_corrupt"

    # System faults
    COMPONENT_CRASH = "component_crash"
    BROKER_DISCONNECT = "broker_disconnect"


@dataclass
class Fault:
    """Definition of a fault to inject."""

    fault_type: FaultType
    target: str  # Component ID or "*" for all
    parameters: dict[str, Any] = field(default_factory=dict)

    # Timing
    start_time: float | None = None  # Simulation time to start (None = immediate)
    duration: float | None = None  # Duration in sim seconds (None = permanent)
    probability: float = 1.0  # Probability of fault occurring (0-1)

    # State
    active: bool = False
    activated_at: float | None = None


class FaultInjector:
    """
    Fault injection system for testing component resilience.

    Supports:
    - Scheduled faults (at specific simulation times)
    - Probabilistic faults
    - Duration-limited faults
    - Multiple concurrent faults
    """

    def __init__(self) -> None:
        """Initialize the fault injector."""
        self._faults: list[Fault] = []
        self._active_faults: dict[str, list[Fault]] = {}  # target -> faults
        self._fault_handlers: dict[FaultType, list[Callable[[Fault], None]]] = {}
        self._current_time = 0.0

    @property
    def active_fault_count(self) -> int:
        """Get the number of active faults."""
        return sum(len(faults) for faults in self._active_faults.values())

    def add_fault(self, fault: Fault) -> None:
        """
        Add a fault to be injected.

        Args:
            fault: The fault definition.
        """
        self._faults.append(fault)

    def inject(
        self,
        fault_type: FaultType,
        target: str,
        duration: float | None = None,
        **parameters: Any,
    ) -> Fault:
        """
        Immediately inject a fault.

        Args:
            fault_type: Type of fault.
            target: Target component ID.
            duration: How long the fault lasts (None = permanent).
            **parameters: Fault-specific parameters.

        Returns:
            The created fault.
        """
        fault = Fault(
            fault_type=fault_type,
            target=target,
            parameters=parameters,
            duration=duration,
            start_time=self._current_time,
        )
        self._faults.append(fault)
        self._activate_fault(fault)
        return fault

    def schedule_fault(
        self,
        fault_type: FaultType,
        target: str,
        start_time: float,
        duration: float | None = None,
        probability: float = 1.0,
        **parameters: Any,
    ) -> Fault:
        """
        Schedule a fault for later injection.

        Args:
            fault_type: Type of fault.
            target: Target component ID.
            start_time: Simulation time to activate.
            duration: How long the fault lasts.
            probability: Probability of activation (0-1).
            **parameters: Fault-specific parameters.

        Returns:
            The created fault.
        """
        fault = Fault(
            fault_type=fault_type,
            target=target,
            parameters=parameters,
            start_time=start_time,
            duration=duration,
            probability=probability,
        )
        self._faults.append(fault)
        return fault

    def remove_fault(self, fault: Fault) -> None:
        """Remove a fault."""
        if fault in self._faults:
            self._faults.remove(fault)
        self._deactivate_fault(fault)

    def clear_faults(self, target: str | None = None) -> None:
        """
        Clear faults.

        Args:
            target: If specified, only clear faults for this target.
        """
        if target is None:
            self._faults.clear()
            self._active_faults.clear()
        else:
            self._faults = [f for f in self._faults if f.target != target]
            if target in self._active_faults:
                del self._active_faults[target]

    def get_active_faults(self, target: str) -> list[Fault]:
        """Get active faults for a target."""
        faults = self._active_faults.get(target, [])
        # Also include wildcard faults
        faults.extend(self._active_faults.get("*", []))
        return faults

    def has_fault(self, target: str, fault_type: FaultType) -> bool:
        """Check if a target has an active fault of a given type."""
        for fault in self.get_active_faults(target):
            if fault.fault_type == fault_type:
                return True
        return False

    def on_fault(self, fault_type: FaultType, handler: Callable[[Fault], None]) -> None:
        """
        Register a handler for when a fault is activated.

        Args:
            fault_type: Type of fault to handle.
            handler: Callback function.
        """
        if fault_type not in self._fault_handlers:
            self._fault_handlers[fault_type] = []
        self._fault_handlers[fault_type].append(handler)

    def update(self, current_time: float) -> list[Fault]:
        """
        Update fault states based on simulation time.

        Args:
            current_time: Current simulation time.

        Returns:
            List of newly activated faults.
        """
        self._current_time = current_time
        newly_activated: list[Fault] = []

        for fault in self._faults:
            # Check if fault should activate
            if not fault.active and fault.start_time is not None:
                if current_time >= fault.start_time:
                    # Check probability
                    if random.random() <= fault.probability:
                        self._activate_fault(fault)
                        newly_activated.append(fault)

            # Check if fault should deactivate
            if fault.active and fault.duration is not None:
                if fault.activated_at is not None:
                    elapsed = current_time - fault.activated_at
                    if elapsed >= fault.duration:
                        self._deactivate_fault(fault)

        return newly_activated

    def _activate_fault(self, fault: Fault) -> None:
        """Activate a fault."""
        fault.active = True
        fault.activated_at = self._current_time

        if fault.target not in self._active_faults:
            self._active_faults[fault.target] = []
        self._active_faults[fault.target].append(fault)

        # Call handlers
        handlers = self._fault_handlers.get(fault.fault_type, [])
        for handler in handlers:
            try:
                handler(fault)
            except Exception:
                pass

    def _deactivate_fault(self, fault: Fault) -> None:
        """Deactivate a fault."""
        fault.active = False

        if fault.target in self._active_faults:
            if fault in self._active_faults[fault.target]:
                self._active_faults[fault.target].remove(fault)

    def apply_sensor_fault(self, target: str, value: float) -> tuple[float, bool]:
        """
        Apply sensor faults to a value.

        Args:
            target: Sensor component ID.
            value: Original sensor value.

        Returns:
            Tuple of (modified_value, should_fail).
        """
        faults = self.get_active_faults(target)

        for fault in faults:
            if fault.fault_type == FaultType.SENSOR_FAILURE:
                return (value, True)  # Raise error

            elif fault.fault_type == FaultType.SENSOR_INTERMITTENT:
                if random.random() < fault.parameters.get("failure_rate", 0.1):
                    return (value, True)

            elif fault.fault_type == FaultType.SENSOR_STUCK:
                return (fault.parameters.get("stuck_value", value), False)

            elif fault.fault_type == FaultType.SENSOR_OFFSET:
                offset = fault.parameters.get("offset", 0.0)
                value += offset

            elif fault.fault_type == FaultType.SENSOR_NOISE:
                noise_level = fault.parameters.get("noise_stddev", 5.0)
                value += random.gauss(0, noise_level)

            elif fault.fault_type == FaultType.SENSOR_DRIFT:
                drift_rate = fault.parameters.get("drift_rate", 0.01)
                if fault.activated_at is not None:
                    elapsed = self._current_time - fault.activated_at
                    value += drift_rate * elapsed

        return (value, False)

    def apply_actuator_fault(self, target: str, command: Any) -> tuple[Any, bool]:
        """
        Apply actuator faults to a command.

        Args:
            target: Actuator component ID.
            command: Original command.

        Returns:
            Tuple of (modified_command, should_fail).
        """
        faults = self.get_active_faults(target)

        for fault in faults:
            if fault.fault_type == FaultType.ACTUATOR_FAILURE:
                return (command, True)

            elif fault.fault_type == FaultType.ACTUATOR_INTERMITTENT:
                if random.random() < fault.parameters.get("failure_rate", 0.1):
                    return (command, True)

            elif fault.fault_type == FaultType.ACTUATOR_STUCK_ON:
                return (True, False)

            elif fault.fault_type == FaultType.ACTUATOR_STUCK_OFF:
                return (False, False)

        return (command, False)

    def get_state(self) -> dict[str, Any]:
        """Get the fault injector state."""
        return {
            "current_time": self._current_time,
            "total_faults": len(self._faults),
            "active_faults": self.active_fault_count,
            "faults": [
                {
                    "type": f.fault_type.value,
                    "target": f.target,
                    "active": f.active,
                    "parameters": f.parameters,
                }
                for f in self._faults
            ],
        }
