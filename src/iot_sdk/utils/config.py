"""Configuration loading and validation."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class BrokerConfig(BaseModel):
    """Broker configuration."""

    type: str = "local"
    host: str = "localhost"
    port: int = 1883
    username: str | None = None
    password: str | None = None

    model_config = {"extra": "allow"}


class SimulationConfig(BaseModel):
    """Simulation configuration."""

    time_scale: float = 1.0
    environment: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


class ApiConfig(BaseModel):
    """API configuration."""

    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 8080
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    model_config = {"extra": "allow"}


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = "INFO"
    format: str = "json"  # json or text
    output: str = "stdout"  # stdout, stderr, or file path

    model_config = {"extra": "allow"}


class ComponentConfigEntry(BaseModel):
    """Configuration entry for a single component."""

    id: str
    type: str
    name: str | None = None
    backend: str = "simulated"
    config: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


class SystemConfig(BaseModel):
    """Complete system configuration."""

    system: dict[str, Any] = Field(default_factory=dict)
    components: list[ComponentConfigEntry] = Field(default_factory=list)

    @property
    def name(self) -> str:
        """Get the system name."""
        return self.system.get("name", "iot-system")

    @property
    def mode(self) -> str:
        """Get the system mode (simulation, hardware, hybrid)."""
        return self.system.get("mode", "simulation")

    @property
    def broker(self) -> BrokerConfig:
        """Get the broker configuration."""
        broker_dict = self.system.get("broker", {})
        return BrokerConfig(**broker_dict)

    @property
    def simulation(self) -> SimulationConfig:
        """Get the simulation configuration."""
        sim_dict = self.system.get("simulation", {})
        return SimulationConfig(**sim_dict)

    @property
    def api(self) -> ApiConfig:
        """Get the API configuration."""
        api_dict = self.system.get("api", {})
        return ApiConfig(**api_dict)

    @property
    def logging(self) -> LoggingConfig:
        """Get the logging configuration."""
        logging_dict = self.system.get("logging", {})
        return LoggingConfig(**logging_dict)

    model_config = {"extra": "allow"}


class ConfigLoader:
    """
    Configuration loader with environment variable support.

    Supports:
    - YAML configuration files
    - Environment variable substitution (${VAR_NAME} or ${VAR_NAME:-default})
    - Multiple config file merging
    """

    # Pattern for environment variable substitution
    ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")

    def __init__(self) -> None:
        """Initialize the config loader."""
        self._configs: list[dict[str, Any]] = []

    def load_file(self, path: str | Path) -> dict[str, Any]:
        """
        Load a configuration file.

        Args:
            path: Path to the YAML configuration file.

        Returns:
            The loaded configuration dictionary.

        Raises:
            FileNotFoundError: If the file doesn't exist.
            yaml.YAMLError: If the file is not valid YAML.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")

        with open(path) as f:
            content = f.read()

        # Substitute environment variables
        content = self._substitute_env_vars(content)

        # Parse YAML
        config = yaml.safe_load(content)
        if config is None:
            config = {}

        self._configs.append(config)
        return config

    def load_string(self, content: str) -> dict[str, Any]:
        """
        Load configuration from a string.

        Args:
            content: YAML configuration string.

        Returns:
            The loaded configuration dictionary.
        """
        content = self._substitute_env_vars(content)
        config = yaml.safe_load(content)
        if config is None:
            config = {}

        self._configs.append(config)
        return config

    def load_dict(self, config: dict[str, Any]) -> dict[str, Any]:
        """
        Load configuration from a dictionary.

        Args:
            config: Configuration dictionary.

        Returns:
            The configuration dictionary.
        """
        self._configs.append(config)
        return config

    def merge(self) -> dict[str, Any]:
        """
        Merge all loaded configurations.

        Later configurations override earlier ones.

        Returns:
            The merged configuration dictionary.
        """
        result: dict[str, Any] = {}
        for config in self._configs:
            result = self._deep_merge(result, config)
        return result

    def get_system_config(self) -> SystemConfig:
        """
        Get the merged configuration as a SystemConfig.

        Returns:
            The validated SystemConfig.
        """
        merged = self.merge()
        return SystemConfig(**merged)

    def _substitute_env_vars(self, content: str) -> str:
        """
        Substitute environment variables in content.

        Supports:
        - ${VAR_NAME} - substitutes with env var value, or empty if not set
        - ${VAR_NAME:-default} - substitutes with default if not set

        Args:
            content: String content with env var placeholders.

        Returns:
            Content with env vars substituted.
        """
        def replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            default = match.group(2)
            value = os.environ.get(var_name)
            if value is not None:
                return value
            if default is not None:
                return default
            return ""

        return self.ENV_VAR_PATTERN.sub(replace, content)

    def _deep_merge(
        self,
        base: dict[str, Any],
        override: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Deep merge two dictionaries.

        Args:
            base: Base dictionary.
            override: Dictionary with overriding values.

        Returns:
            Merged dictionary.
        """
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def clear(self) -> None:
        """Clear all loaded configurations."""
        self._configs.clear()


def load_config(path: str | Path) -> SystemConfig:
    """
    Load a system configuration from a file.

    This is a convenience function for simple use cases.

    Args:
        path: Path to the configuration file.

    Returns:
        The validated SystemConfig.

    Example:
        config = load_config("config.yaml")
        print(config.name)
        print(config.broker.type)
    """
    loader = ConfigLoader()
    loader.load_file(path)
    return loader.get_system_config()


def validate_component_config(
    component_type: str,
    config: dict[str, Any],
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Validate component configuration against a schema.

    Args:
        component_type: The component type for error messages.
        config: The configuration to validate.
        schema: Optional JSON schema for validation.

    Returns:
        The validated configuration.

    Raises:
        ValueError: If validation fails.
    """
    # Basic validation
    if "id" not in config:
        raise ValueError(f"Component config missing 'id' for type {component_type}")

    # TODO: Add JSON schema validation if schema provided

    return config
