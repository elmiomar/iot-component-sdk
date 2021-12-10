"""Hardware Abstraction Layer for IoT SDK."""

from iot_sdk.hal.backend import Backend, BackendType, BackendConfig
from iot_sdk.hal.mock import MockBackend, MockSensorBackend, MockActuatorBackend
from iot_sdk.hal.simulated import SimulatedBackend, SimulatedSensorBackend, SimulatedActuatorBackend

__all__ = [
    "Backend",
    "BackendType",
    "BackendConfig",
    "MockBackend",
    "MockSensorBackend",
    "MockActuatorBackend",
    "SimulatedBackend",
    "SimulatedSensorBackend",
    "SimulatedActuatorBackend",
]
