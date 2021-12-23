"""Tests for configuration loading."""

import os
import tempfile
from pathlib import Path

import pytest

from iot_sdk.utils.config import ConfigLoader, load_config, SystemConfig


class TestConfigLoader:
    """Tests for ConfigLoader."""

    def test_load_basic_yaml(self) -> None:
        """Test loading a basic YAML file."""
        yaml_content = """
system:
  name: test-system
  mode: simulation

components:
  - id: sensor-1
    type: sensor.temperature
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            f.flush()

            try:
                loader = ConfigLoader()
                config = loader.load_file(f.name)

                assert config["system"]["name"] == "test-system"
                assert len(config["components"]) == 1
            finally:
                os.unlink(f.name)

    def test_load_string(self) -> None:
        """Test loading from a string."""
        yaml_content = """
system:
  name: test-system
"""
        loader = ConfigLoader()
        config = loader.load_string(yaml_content)

        assert config["system"]["name"] == "test-system"

    def test_load_dict(self) -> None:
        """Test loading from a dictionary."""
        loader = ConfigLoader()
        config = loader.load_dict({
            "system": {"name": "test-system"},
        })

        assert config["system"]["name"] == "test-system"

    def test_file_not_found(self) -> None:
        """Test error on missing file."""
        loader = ConfigLoader()

        with pytest.raises(FileNotFoundError):
            loader.load_file("/nonexistent/path/config.yaml")

    def test_env_var_substitution(self) -> None:
        """Test environment variable substitution."""
        os.environ["TEST_HOST"] = "localhost"
        os.environ["TEST_PORT"] = "1883"

        yaml_content = """
system:
  broker:
    host: ${TEST_HOST}
    port: ${TEST_PORT}
"""
        try:
            loader = ConfigLoader()
            config = loader.load_string(yaml_content)

            assert config["system"]["broker"]["host"] == "localhost"
            # YAML parses the string "1883" as an integer
            assert config["system"]["broker"]["port"] == 1883
        finally:
            del os.environ["TEST_HOST"]
            del os.environ["TEST_PORT"]

    def test_env_var_default(self) -> None:
        """Test environment variable with default value."""
        # Make sure the var doesn't exist
        if "TEST_MISSING" in os.environ:
            del os.environ["TEST_MISSING"]

        yaml_content = """
system:
  value: ${TEST_MISSING:-default_value}
"""
        loader = ConfigLoader()
        config = loader.load_string(yaml_content)

        assert config["system"]["value"] == "default_value"

    def test_env_var_missing_no_default(self) -> None:
        """Test missing environment variable without default."""
        if "TEST_MISSING" in os.environ:
            del os.environ["TEST_MISSING"]

        yaml_content = """
system:
  value: "${TEST_MISSING}"
"""
        loader = ConfigLoader()
        config = loader.load_string(yaml_content)

        # Should be empty string (quoted to ensure YAML treats as string)
        assert config["system"]["value"] == ""

    def test_merge_configs(self) -> None:
        """Test merging multiple configurations."""
        loader = ConfigLoader()

        loader.load_dict({
            "system": {
                "name": "base-system",
                "mode": "simulation",
            },
            "components": [{"id": "comp-1"}],
        })

        loader.load_dict({
            "system": {
                "name": "override-system",  # Override
            },
            "extra": "value",  # New key
        })

        merged = loader.merge()

        assert merged["system"]["name"] == "override-system"
        assert merged["system"]["mode"] == "simulation"  # Preserved
        assert merged["extra"] == "value"

    def test_deep_merge(self) -> None:
        """Test deep merging of nested configs."""
        loader = ConfigLoader()

        loader.load_dict({
            "system": {
                "broker": {
                    "host": "localhost",
                    "port": 1883,
                },
            },
        })

        loader.load_dict({
            "system": {
                "broker": {
                    "port": 8883,  # Override just port
                },
            },
        })

        merged = loader.merge()

        assert merged["system"]["broker"]["host"] == "localhost"
        assert merged["system"]["broker"]["port"] == 8883

    def test_get_system_config(self) -> None:
        """Test getting a validated SystemConfig."""
        loader = ConfigLoader()

        loader.load_dict({
            "system": {
                "name": "test-system",
                "mode": "simulation",
                "broker": {"type": "local"},
            },
            "components": [
                {"id": "sensor-1", "type": "sensor.temperature"},
            ],
        })

        config = loader.get_system_config()

        assert isinstance(config, SystemConfig)
        assert config.name == "test-system"
        assert config.mode == "simulation"
        assert config.broker.type == "local"
        assert len(config.components) == 1

    def test_clear(self) -> None:
        """Test clearing loaded configs."""
        loader = ConfigLoader()

        loader.load_dict({"key": "value"})
        assert loader.merge() == {"key": "value"}

        loader.clear()
        assert loader.merge() == {}


class TestSystemConfig:
    """Tests for SystemConfig."""

    def test_default_values(self) -> None:
        """Test default configuration values."""
        config = SystemConfig()

        assert config.name == "iot-system"
        assert config.mode == "simulation"
        assert config.broker.type == "local"
        assert config.api.enabled is True
        assert config.logging.level == "INFO"

    def test_broker_config(self) -> None:
        """Test broker configuration access."""
        config = SystemConfig(system={
            "broker": {
                "type": "mqtt",
                "host": "broker.example.com",
                "port": 8883,
            }
        })

        assert config.broker.type == "mqtt"
        assert config.broker.host == "broker.example.com"
        assert config.broker.port == 8883

    def test_simulation_config(self) -> None:
        """Test simulation configuration access."""
        config = SystemConfig(system={
            "simulation": {
                "time_scale": 10.0,
                "environment": {
                    "initial_conditions": {"temperature": 25.0},
                },
            }
        })

        assert config.simulation.time_scale == 10.0
        assert config.simulation.environment["initial_conditions"]["temperature"] == 25.0

    def test_components_list(self) -> None:
        """Test components configuration."""
        config = SystemConfig(components=[
            {"id": "sensor-1", "type": "sensor.temperature"},
            {"id": "pump-1", "type": "actuator.pump"},
        ])

        assert len(config.components) == 2
        assert config.components[0].id == "sensor-1"
        assert config.components[1].type == "actuator.pump"


class TestLoadConfig:
    """Tests for the load_config convenience function."""

    def test_load_config_file(self) -> None:
        """Test the convenience function."""
        yaml_content = """
system:
  name: quick-test
  mode: hardware

components:
  - id: sensor-1
    type: sensor.temperature
    config:
      interval: 30
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            f.flush()

            try:
                config = load_config(f.name)

                assert config.name == "quick-test"
                assert config.mode == "hardware"
                assert len(config.components) == 1
                assert config.components[0].config["interval"] == 30
            finally:
                os.unlink(f.name)
