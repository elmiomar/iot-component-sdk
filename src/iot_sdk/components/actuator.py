"""Actuator base class with simulation support."""

from __future__ import annotations

import asyncio
from abc import abstractmethod
from typing import Any

from pydantic import Field

from iot_sdk.core.component import Component, ComponentConfig
from iot_sdk.core.message import Message, MessageType
from iot_sdk.hal.backend import ActuatorBackend
from iot_sdk.hal.mock import MockActuatorBackend
from iot_sdk.hal.simulated import SimulatedActuatorBackend, SimulatedActuatorConfig


class ActuatorConfig(ComponentConfig):
    """Configuration for actuators."""

    # Topics
    status_topic: str = "actuators/status"
    command_topic: str = "actuators/command"

    # Actuator settings
    actuator_type: str = "generic"
    initial_state: bool = False

    # Simulation settings
    simulation: SimulatedActuatorConfig = Field(default_factory=SimulatedActuatorConfig)

    # Safety settings
    auto_off_timeout: float | None = None  # Auto turn off after N seconds

    # Location metadata
    zone: int = 0
    location: dict[str, str] = Field(default_factory=dict)


class Actuator(Component):
    """
    Base class for actuator components.

    Actuators respond to commands and control physical devices.
    Supports mock, simulated, and hardware backends.

    Subclasses should:
    - Set `component_type` and `actuator_type`
    - Override `_create_backend` for custom backend creation
    - Override `_apply_state` for side effects
    """

    component_type = "actuator"
    actuator_type = "generic"

    def __init__(
        self,
        config: ActuatorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the actuator."""
        if isinstance(config, dict):
            config = ActuatorConfig(**config)
        super().__init__(config, broker)

        self._actuator_config: ActuatorConfig = config
        self._current_state: bool | float | str = config.initial_state
        self._target_state: bool | float | str | None = None
        self._auto_off_task: asyncio.Task[None] | None = None

        # External state handler (for simulation engine integration)
        self._external_state_handler: Any | None = None

    @property
    def actuator_config(self) -> ActuatorConfig:
        """Get the actuator configuration."""
        return self._actuator_config

    @property
    def current_state(self) -> bool | float | str:
        """Get the current state."""
        return self._current_state

    @property
    def is_on(self) -> bool:
        """Check if actuator is on (for boolean actuators)."""
        return bool(self._current_state)

    def set_external_state_handler(self, handler: Any) -> None:
        """
        Set an external state handler (e.g., simulation engine).

        The handler should have a `set_actuator_state(actuator_id, state, zone)` method.
        """
        self._external_state_handler = handler

    async def _do_start(self) -> None:
        """Start the actuator."""
        # Create backend if not already set
        if self._backend is None:
            self._backend = self._create_backend()

        # Initialize backend
        if self._backend is not None:
            await self._backend.initialize()

        # Subscribe to command topic
        await self.subscribe(
            self._actuator_config.command_topic,
            self._handle_command,
        )

        # Set initial state
        await self._set_state(self._actuator_config.initial_state)

    async def _do_stop(self) -> None:
        """Stop the actuator."""
        # Cancel auto-off task
        if self._auto_off_task is not None:
            self._auto_off_task.cancel()
            try:
                await self._auto_off_task
            except asyncio.CancelledError:
                pass

        # Turn off for safety
        await self._set_state(False)

    def _create_backend(self) -> ActuatorBackend:
        """
        Create the actuator backend based on configuration.

        Override in subclasses for custom backend creation.
        """
        backend_type = self._actuator_config.backend

        if backend_type == "mock":
            return MockActuatorBackend({
                "value": self._actuator_config.initial_state,
            })
        elif backend_type == "simulated":
            return SimulatedActuatorBackend(self._actuator_config.simulation)
        elif backend_type == "hardware":
            return self._create_hardware_backend()
        else:
            return SimulatedActuatorBackend(self._actuator_config.simulation)

    def _create_hardware_backend(self) -> ActuatorBackend:
        """
        Create the hardware backend.

        Override in subclasses for specific hardware.
        """
        raise NotImplementedError(
            f"Hardware backend not implemented for {self.__class__.__name__}"
        )

    def _handle_command(self, message: Message) -> None:
        """Handle incoming command messages."""
        if message.type != MessageType.ACTUATOR_COMMAND:
            return

        payload = message.payload
        action = payload.get("action", "set_state")
        state = payload.get("state")
        require_ack = payload.get("require_ack", False)

        # Schedule state change
        asyncio.create_task(self._process_command(action, state, message, require_ack))

    async def _process_command(
        self,
        action: str,
        state: Any,
        message: Message,
        require_ack: bool,
    ) -> None:
        """Process a command."""
        try:
            if action == "set_state":
                await self._set_state(state)
            elif action == "turn_on":
                await self._set_state(True)
            elif action == "turn_off":
                await self._set_state(False)
            elif action == "toggle":
                await self._set_state(not self._current_state)
            else:
                raise ValueError(f"Unknown action: {action}")

            if require_ack:
                await self._send_ack(message, success=True)

        except Exception as e:
            self._error_count += 1
            self._last_error = str(e)
            if require_ack:
                await self._send_ack(message, success=False, error=str(e))

    async def _set_state(self, state: bool | float | str) -> None:
        """Set the actuator state."""
        self._target_state = state

        # Apply to external handler (simulation engine)
        if self._external_state_handler is not None:
            try:
                success = self._external_state_handler.set_actuator_state(
                    self.id, state, self._actuator_config.zone
                )
                if not success:
                    raise IOError("External handler rejected state change")
            except AttributeError:
                pass

        # Apply to backend
        if self._backend is not None and isinstance(self._backend, ActuatorBackend):
            await self._backend.write(state)

        # Update internal state
        old_state = self._current_state
        self._current_state = state
        self._target_state = None

        # Apply side effects
        await self._apply_state(state)

        # Publish status
        await self._publish_status()

        # Handle auto-off
        if state and self._actuator_config.auto_off_timeout is not None:
            self._schedule_auto_off()

        # Cancel auto-off if turning off
        if not state and self._auto_off_task is not None:
            self._auto_off_task.cancel()
            self._auto_off_task = None

    async def _apply_state(self, state: bool | float | str) -> None:
        """
        Apply any side effects of state change.

        Override in subclasses for specific behavior.
        """
        pass

    async def _publish_status(self) -> None:
        """Publish actuator status message."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.ACTUATOR_STATUS,
            source=self.id,
            topic=self._actuator_config.status_topic,
            payload={
                "state": self._current_state,
                "target_state": self._target_state,
                "transitioning": self._target_state is not None,
                "actuator_type": self.actuator_type,
                "zone": self._actuator_config.zone,
            },
        )

        await self.publish(message)

    async def _send_ack(
        self,
        original_message: Message,
        success: bool,
        error: str | None = None,
    ) -> None:
        """Send command acknowledgment."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.ACTUATOR_ACK,
            source=self.id,
            target=original_message.source,
            topic=f"actuators/ack/{original_message.source}",
            correlation_id=original_message.id,
            payload={
                "success": success,
                "state": self._current_state,
                "error": error,
            },
        )

        await self.publish(message)

    def _schedule_auto_off(self) -> None:
        """Schedule automatic turn-off."""
        if self._auto_off_task is not None:
            self._auto_off_task.cancel()

        async def auto_off() -> None:
            await asyncio.sleep(self._actuator_config.auto_off_timeout or 0)
            await self._set_state(False)

        self._auto_off_task = asyncio.create_task(auto_off())

    def _get_capabilities(self) -> list[str]:
        """Get actuator capabilities."""
        return ["set_state", "turn_on", "turn_off", "toggle"]

    def _get_publish_topics(self) -> list[str]:
        """Get topics this actuator publishes to."""
        return [self._actuator_config.status_topic]

    # Public control methods
    async def turn_on(self) -> None:
        """Turn the actuator on."""
        await self._set_state(True)

    async def turn_off(self) -> None:
        """Turn the actuator off."""
        await self._set_state(False)

    async def toggle(self) -> None:
        """Toggle the actuator state."""
        await self._set_state(not self._current_state)

    async def set_state(self, state: bool | float | str) -> None:
        """Set the actuator to a specific state."""
        await self._set_state(state)
