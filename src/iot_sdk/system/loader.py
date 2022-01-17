"""YAML configuration loader with validation."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class BrokerConfig(BaseModel):
    """Broker configuration."""

    type: str = "local"  # local, mqtt
    host: str = "localhost"
    port: int = 1883
    username: str | None = None
    password: str | None = None
    tls: bool = False

    model_config = {"extra": "allow"}


class ApiConfig(BaseModel):
    """API server configuration."""

    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 8080

    model_config = {"extra": "allow"}


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = "INFO"
    format: str = "text"  # text, json

    model_config = {"extra": "allow"}


class SimulationEnvironmentConfig(BaseModel):
    """Simulation environment configuration."""

    initial_hour: float = 8.0
    num_zones: int = 1
    soil: dict[str, Any] = Field(default_factory=dict)
    temperature: dict[str, Any] = Field(default_factory=dict)
    humidity: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


class SimulationConfig(BaseModel):
    """Simulation configuration."""

    time_scale: float = 1.0
    tick_interval: float = 0.1
    environment: SimulationEnvironmentConfig = Field(
        default_factory=SimulationEnvironmentConfig
    )

    model_config = {"extra": "allow"}


class SystemConfig(BaseModel):
    """System-level configuration."""

    name: str = "IoT System"
    mode: str = "simulation"  # simulation, hardware, hybrid

    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    model_config = {"extra": "allow"}


class ComponentConfig(BaseModel):
    """Individual component configuration."""

    id: str
    type: str
    name: str | None = None
    backend: str = "simulated"
    config: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        """Validate component ID format."""
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9_-]*$", v):
            raise ValueError(
                f"Invalid component ID: {v}. "
                "Must start with a letter and contain only letters, numbers, underscores, and hyphens."
            )
        return v


class ScenarioEvent(BaseModel):
    """A scenario event."""

    time: float  # Seconds from start
    action: str
    parameters: dict[str, Any] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


class ScenarioConfig(BaseModel):
    """Scenario configuration for testing."""

    description: str = ""
    duration: float = 3600  # Default 1 hour
    events: list[ScenarioEvent] = Field(default_factory=list)

    model_config = {"extra": "allow"}


class FullConfig(BaseModel):
    """Complete system configuration."""

    system: SystemConfig = Field(default_factory=SystemConfig)
    components: list[ComponentConfig] = Field(default_factory=list)
    scenarios: dict[str, ScenarioConfig] = Field(default_factory=dict)

    model_config = {"extra": "allow"}


class ConfigLoader:
    """
    Loads and validates YAML configuration files.

    Supports:
    - Environment variable substitution (${VAR} or ${VAR:default})
    - Multiple config file merging
    - Schema validation via Pydantic
    """

    def __init__(self) -> None:
        """Initialize the config loader."""
        self._env_pattern = re.compile(r"\$\{([^}:]+)(?::([^}]*))?\}")

    def load(self, path: str | Path) -> FullConfig:
        """
        Load configuration from a YAML file.

        Args:
            path: Path to the YAML configuration file.

        Returns:
            Validated configuration object.

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the configuration is invalid.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")

        with open(path) as f:
            raw_content = f.read()

        # Substitute environment variables
        content = self._substitute_env_vars(raw_content)

        # Parse YAML
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid YAML in {path}: {e}")

        if data is None:
            data = {}

        # Validate and return
        return self._validate(data)

    def load_dict(self, data: dict[str, Any]) -> FullConfig:
        """
        Load configuration from a dictionary.

        Args:
            data: Configuration dictionary.

        Returns:
            Validated configuration object.
        """
        return self._validate(data)

    def _substitute_env_vars(self, content: str) -> str:
        """Substitute environment variables in the content."""

        def replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            default = match.group(2)

            value = os.environ.get(var_name)
            if value is not None:
                return value
            elif default is not None:
                return default
            else:
                # Return empty string if no default
                return ""

        return self._env_pattern.sub(replace, content)

    def _validate(self, data: dict[str, Any]) -> FullConfig:
        """Validate configuration data."""
        try:
            return FullConfig(**data)
        except Exception as e:
            raise ValueError(f"Invalid configuration: {e}")

    def merge(self, base: FullConfig, override: FullConfig) -> FullConfig:
        """
        Merge two configurations, with override taking precedence.

        Args:
            base: Base configuration.
            override: Override configuration.

        Returns:
            Merged configuration.
        """
        base_dict = base.model_dump()
        override_dict = override.model_dump()

        merged = self._deep_merge(base_dict, override_dict)
        return FullConfig(**merged)

    def _deep_merge(
        self, base: dict[str, Any], override: dict[str, Any]
    ) -> dict[str, Any]:
        """Deep merge two dictionaries."""
        result = base.copy()

        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value

        return result
