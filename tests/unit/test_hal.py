"""Tests for Hardware Abstraction Layer."""

import pytest

from iot_sdk.hal.backend import BackendType, SensorBackend, ActuatorBackend
from iot_sdk.hal.mock import MockSensorBackend, MockActuatorBackend, MockBackendConfig
from iot_sdk.hal.simulated import (
    SimulatedSensorBackend,
    SimulatedSensorConfig,
    SimulatedActuatorBackend,
    SimulatedActuatorConfig,
)


class TestMockSensorBackend:
    """Tests for MockSensorBackend."""

    @pytest.mark.asyncio
    async def test_basic_read(self) -> None:
        """Test basic sensor read."""
        backend = MockSensorBackend({"value": 25.0})
        await backend.initialize()

        value = await backend.read()
        assert value == 25.0

    @pytest.mark.asyncio
    async def test_read_requires_init(self) -> None:
        """Test that read requires initialization."""
        backend = MockSensorBackend({"value": 25.0})

        with pytest.raises(RuntimeError, match="not initialized"):
            await backend.read()

    @pytest.mark.asyncio
    async def test_set_value(self) -> None:
        """Test setting a new value."""
        backend = MockSensorBackend({"value": 25.0})
        await backend.initialize()

        assert await backend.read() == 25.0

        backend.set_value(30.0)
        assert await backend.read() == 30.0

    @pytest.mark.asyncio
    async def test_value_sequence(self) -> None:
        """Test reading a sequence of values."""
        backend = MockSensorBackend()
        await backend.initialize()

        backend.set_values([10.0, 20.0, 30.0])

        assert await backend.read() == 10.0
        assert await backend.read() == 20.0
        assert await backend.read() == 30.0
        # Should loop back
        assert await backend.read() == 10.0

    @pytest.mark.asyncio
    async def test_read_count(self) -> None:
        """Test read count tracking."""
        backend = MockSensorBackend({"value": 25.0})
        await backend.initialize()

        assert backend.read_count == 0

        await backend.read()
        await backend.read()
        await backend.read()

        assert backend.read_count == 3

    @pytest.mark.asyncio
    async def test_failure_simulation(self) -> None:
        """Test simulated read failure."""
        backend = MockSensorBackend({
            "value": 25.0,
            "raise_on_read": True,
            "error_message": "Sensor disconnected",
        })
        await backend.initialize()

        with pytest.raises(IOError, match="Sensor disconnected"):
            await backend.read()

    @pytest.mark.asyncio
    async def test_reset(self) -> None:
        """Test reset functionality."""
        backend = MockSensorBackend()
        await backend.initialize()

        backend.set_values([10.0, 20.0, 30.0])
        await backend.read()
        await backend.read()

        backend.reset()

        assert backend.read_count == 0
        assert await backend.read() == 10.0


class TestMockActuatorBackend:
    """Tests for MockActuatorBackend."""

    @pytest.mark.asyncio
    async def test_basic_write(self) -> None:
        """Test basic actuator write."""
        backend = MockActuatorBackend({"value": False})
        await backend.initialize()

        await backend.write(True)
        assert backend.current_state is True

    @pytest.mark.asyncio
    async def test_write_requires_init(self) -> None:
        """Test that write requires initialization."""
        backend = MockActuatorBackend({"value": False})

        with pytest.raises(RuntimeError, match="not initialized"):
            await backend.write(True)

    @pytest.mark.asyncio
    async def test_state_history(self) -> None:
        """Test state history tracking."""
        backend = MockActuatorBackend({"value": False})
        await backend.initialize()

        await backend.write(True)
        await backend.write(False)
        await backend.write(True)

        assert backend.state_history == [True, False, True]

    @pytest.mark.asyncio
    async def test_turn_on_off(self) -> None:
        """Test turn_on and turn_off methods."""
        backend = MockActuatorBackend({"value": False})
        await backend.initialize()

        assert backend.current_state is False

        await backend.turn_on()
        assert backend.current_state is True

        await backend.turn_off()
        assert backend.current_state is False

    @pytest.mark.asyncio
    async def test_toggle(self) -> None:
        """Test toggle method."""
        backend = MockActuatorBackend({"value": False})
        await backend.initialize()

        await backend.toggle()
        assert backend.current_state is True

        await backend.toggle()
        assert backend.current_state is False

    @pytest.mark.asyncio
    async def test_failure_simulation(self) -> None:
        """Test simulated write failure."""
        backend = MockActuatorBackend({"value": False})
        await backend.initialize()

        backend.set_should_fail(True, "Motor stuck")

        with pytest.raises(IOError, match="Motor stuck"):
            await backend.write(True)


class TestSimulatedSensorBackend:
    """Tests for SimulatedSensorBackend."""

    @pytest.mark.asyncio
    async def test_basic_read(self) -> None:
        """Test basic simulated read with noise."""
        config = SimulatedSensorConfig(
            base_value=25.0,
            noise_stddev=0.0,  # No noise for deterministic test
        )
        backend = SimulatedSensorBackend(config)
        await backend.initialize()

        value = await backend.read()
        assert value == 25.0

    @pytest.mark.asyncio
    async def test_noise(self) -> None:
        """Test that noise is applied."""
        config = SimulatedSensorConfig(
            base_value=25.0,
            noise_stddev=1.0,
        )
        backend = SimulatedSensorBackend(config)
        await backend.initialize()

        # Read multiple values
        values = [await backend.read() for _ in range(100)]

        # Values should vary around base value
        assert min(values) < 25.0
        assert max(values) > 25.0

        # Average should be close to base value
        avg = sum(values) / len(values)
        assert 24.0 < avg < 26.0

    @pytest.mark.asyncio
    async def test_bounds(self) -> None:
        """Test value bounds."""
        config = SimulatedSensorConfig(
            base_value=25.0,
            noise_stddev=10.0,  # Large noise
            min_value=20.0,
            max_value=30.0,
        )
        backend = SimulatedSensorBackend(config)
        await backend.initialize()

        # Read multiple values
        values = [await backend.read() for _ in range(100)]

        # All values should be within bounds
        assert all(20.0 <= v <= 30.0 for v in values)

    @pytest.mark.asyncio
    async def test_external_value(self) -> None:
        """Test external value injection."""
        config = SimulatedSensorConfig(
            base_value=25.0,
            noise_stddev=0.0,
        )
        backend = SimulatedSensorBackend(config)
        await backend.initialize()

        # Without external value
        assert await backend.read() == 25.0

        # With external value
        backend.set_external_value(30.0)
        assert await backend.read() == 30.0

        # Clear external value
        backend.clear_external_value()
        assert await backend.read() == 25.0

    @pytest.mark.asyncio
    async def test_failure_probability(self) -> None:
        """Test random failure simulation."""
        config = SimulatedSensorConfig(
            base_value=25.0,
            failure_probability=1.0,  # Always fail
        )
        backend = SimulatedSensorBackend(config)
        await backend.initialize()

        with pytest.raises(IOError, match="Simulated sensor failure"):
            await backend.read()


class TestSimulatedActuatorBackend:
    """Tests for SimulatedActuatorBackend."""

    @pytest.mark.asyncio
    async def test_basic_write(self) -> None:
        """Test basic simulated write."""
        config = SimulatedActuatorConfig(
            initial_state=False,
            response_time_ms=0,  # Instant for test
        )
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        await backend.write(True)
        assert backend.current_state is True

    @pytest.mark.asyncio
    async def test_initial_state(self) -> None:
        """Test initial state configuration."""
        config = SimulatedActuatorConfig(initial_state=True)
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        assert backend.current_state is True

    @pytest.mark.asyncio
    async def test_cycle_count(self) -> None:
        """Test cycle count tracking."""
        config = SimulatedActuatorConfig(response_time_ms=0)
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        assert backend.cycle_count == 0

        await backend.write(True)
        await backend.write(False)
        await backend.write(True)

        assert backend.cycle_count == 3

    @pytest.mark.asyncio
    async def test_stuck_on(self) -> None:
        """Test stuck on failure mode."""
        config = SimulatedActuatorConfig(
            initial_state=True,
            stuck_on=True,
            response_time_ms=0,
        )
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        with pytest.raises(IOError, match="stuck in ON position"):
            await backend.write(False)

    @pytest.mark.asyncio
    async def test_stuck_off(self) -> None:
        """Test stuck off failure mode."""
        config = SimulatedActuatorConfig(
            initial_state=False,
            stuck_off=True,
            response_time_ms=0,
        )
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        with pytest.raises(IOError, match="stuck in OFF position"):
            await backend.write(True)

    @pytest.mark.asyncio
    async def test_repair(self) -> None:
        """Test repair after failure."""
        config = SimulatedActuatorConfig(
            failure_probability=1.0,  # Always fail
            response_time_ms=0,
        )
        backend = SimulatedActuatorBackend(config)
        await backend.initialize()

        # First write fails
        with pytest.raises(IOError):
            await backend.write(True)

        # Repair and try again
        backend.repair()
        backend._sim_config.failure_probability = 0.0

        await backend.write(True)
        assert backend.current_state is True
