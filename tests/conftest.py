"""Pytest fixtures for IoT SDK tests."""

from __future__ import annotations

import asyncio
from typing import AsyncGenerator, Generator

import pytest

from iot_sdk.core.broker import LocalBroker
from iot_sdk.core.component import Component, ComponentConfig
from iot_sdk.core.message import Message, MessageType
from iot_sdk.hal.mock import MockSensorBackend, MockActuatorBackend


@pytest.fixture
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create an event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def broker() -> AsyncGenerator[LocalBroker, None]:
    """Create a connected local broker."""
    broker = LocalBroker()
    await broker.connect()
    yield broker
    await broker.disconnect()


@pytest.fixture
def mock_sensor_backend() -> MockSensorBackend:
    """Create a mock sensor backend."""
    return MockSensorBackend({"value": 25.0})


@pytest.fixture
def mock_actuator_backend() -> MockActuatorBackend:
    """Create a mock actuator backend."""
    return MockActuatorBackend({"value": False})


@pytest.fixture
def component_config() -> ComponentConfig:
    """Create a basic component configuration."""
    return ComponentConfig(
        id="test-component",
        name="Test Component",
        backend="mock",
    )


@pytest.fixture
def sample_message() -> Message:
    """Create a sample message for testing."""
    return Message(
        type=MessageType.SENSOR_READING,
        source="test-sensor",
        topic="sensors/test/value",
        payload={"value": 25.0, "unit": "celsius"},
    )


class TestComponent(Component):
    """A simple component implementation for testing."""

    component_type = "test"

    def __init__(self, config: ComponentConfig | dict, broker: LocalBroker | None = None):
        super().__init__(config, broker)
        self.started = False
        self.stopped = False
        self.received_messages: list[Message] = []

    async def _do_start(self) -> None:
        self.started = True

    async def _do_stop(self) -> None:
        self.stopped = True

    def _get_capabilities(self) -> list[str]:
        return ["test"]

    def on_test_message(self, message: Message) -> None:
        self.received_messages.append(message)


@pytest.fixture
def test_component(component_config: ComponentConfig, broker: LocalBroker) -> TestComponent:
    """Create a test component."""
    return TestComponent(component_config, broker)
