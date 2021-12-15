"""Processor base class for data transformation."""

from __future__ import annotations

import asyncio
from abc import abstractmethod
from typing import Any

from pydantic import Field

from iot_sdk.core.component import Component, ComponentConfig
from iot_sdk.core.message import Message, MessageType


class ProcessorConfig(ComponentConfig):
    """Configuration for processors."""

    # Topics
    input_topic: str = "sensors/#"
    output_topic: str = "processed/output"

    # Processing settings
    processor_type: str = "generic"


class Processor(Component):
    """
    Base class for data processing components.

    Processors subscribe to input topics, transform the data,
    and publish results to output topics.

    Subclasses should:
    - Set `component_type` and `processor_type`
    - Override `_process` for the actual transformation
    """

    component_type = "processor"
    processor_type = "generic"

    def __init__(
        self,
        config: ProcessorConfig | dict[str, Any],
        broker: Any | None = None,
    ) -> None:
        """Initialize the processor."""
        if isinstance(config, dict):
            config = ProcessorConfig(**config)
        super().__init__(config, broker)

        self._processor_config: ProcessorConfig = config
        self._message_count = 0

    @property
    def processor_config(self) -> ProcessorConfig:
        """Get the processor configuration."""
        return self._processor_config

    async def _do_start(self) -> None:
        """Start the processor."""
        # Subscribe to input topic
        await self.subscribe(
            self._processor_config.input_topic,
            self._handle_input,
        )

    async def _do_stop(self) -> None:
        """Stop the processor."""
        pass

    def _handle_input(self, message: Message) -> None:
        """Handle incoming messages."""
        self._message_count += 1
        asyncio.create_task(self._process_message(message))

    async def _process_message(self, message: Message) -> None:
        """Process a message and publish results."""
        try:
            result = await self._process(message)
            if result is not None:
                await self._publish_output(result, message)
        except Exception as e:
            self._error_count += 1
            self._last_error = str(e)

    @abstractmethod
    async def _process(self, message: Message) -> Any | None:
        """
        Process an incoming message.

        Args:
            message: The incoming message.

        Returns:
            Result to publish, or None to skip publishing.
        """
        pass

    async def _publish_output(self, result: Any, source_message: Message) -> None:
        """Publish processing result."""
        if self._broker is None:
            return

        message = Message(
            type=MessageType.PROCESSOR_OUTPUT,
            source=self.id,
            topic=self._processor_config.output_topic,
            causation_id=source_message.id,
            payload=result if isinstance(result, dict) else {"value": result},
        )

        await self.publish(message)

    def _get_capabilities(self) -> list[str]:
        """Get processor capabilities."""
        return ["process"]

    def _get_publish_topics(self) -> list[str]:
        """Get topics this processor publishes to."""
        return [self._processor_config.output_topic]
