"""System runner for executing IoT systems."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path
from typing import Any

from iot_sdk.system.builder import SystemBuilder, BuiltSystem
from iot_sdk.system.loader import FullConfig


class SystemRunner:
    """
    Runs IoT systems with proper lifecycle management.

    Handles:
    - System startup and shutdown
    - Signal handling (SIGINT, SIGTERM)
    - API server integration
    - Graceful shutdown
    """

    def __init__(self, system: BuiltSystem) -> None:
        """
        Initialize the runner with a built system.

        Args:
            system: The built system to run.
        """
        self.system = system
        self._shutdown_event: asyncio.Event | None = None
        self._api_server: Any = None

    @classmethod
    def from_config(cls, config_path: str | Path) -> "SystemRunner":
        """
        Create a runner from a configuration file.

        Args:
            config_path: Path to the YAML configuration file.

        Returns:
            SystemRunner instance.
        """
        builder = SystemBuilder()
        system = builder.build_from_file(config_path)
        return cls(system)

    @classmethod
    def from_dict(cls, config_dict: dict[str, Any]) -> "SystemRunner":
        """
        Create a runner from a configuration dictionary.

        Args:
            config_dict: Configuration dictionary.

        Returns:
            SystemRunner instance.
        """
        builder = SystemBuilder()
        system = builder.build_from_dict(config_dict)
        return cls(system)

    async def run(self, with_api: bool = True) -> None:
        """
        Run the system until stopped.

        Args:
            with_api: Whether to start the API server.
        """
        self._shutdown_event = asyncio.Event()

        # Set up signal handlers
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self._handle_signal)

        try:
            print(f"Starting system: {self.system.name}")
            print(f"Mode: {self.system.mode}")
            print(f"Components: {len(self.system.components)}")
            print("-" * 40)

            # Start the system
            await self.system.start()

            # Print component status
            for comp in self.system.components:
                print(f"  Started: {comp.name} ({comp.component_type})")

            # Start API server if requested
            if with_api and self.system.config.system.api.enabled:
                await self._start_api_server()

            print("-" * 40)
            print("System running. Press Ctrl+C to stop.")

            # Wait for shutdown signal
            await self._shutdown_event.wait()

        finally:
            print("\nShutting down...")

            # Stop API server
            if self._api_server is not None:
                await self._stop_api_server()

            # Stop system
            await self.system.stop()

            print("System stopped.")

    def _handle_signal(self) -> None:
        """Handle shutdown signals."""
        if self._shutdown_event is not None:
            self._shutdown_event.set()

    async def _start_api_server(self) -> None:
        """Start the API server."""
        try:
            import uvicorn
            from iot_sdk.api.app import create_app
            from iot_sdk.api.state import app_state

            api_config = self.system.config.system.api

            # Initialize app state with our system's components
            app_state.system_name = self.system.name
            app_state.mode = self.system.mode
            app_state.broker = self.system.broker
            app_state.registry = self.system.registry
            app_state.simulation = self.system.simulation
            app_state._running = True

            # Register components with app state
            for comp in self.system.components:
                app_state.register_component(comp.id, comp)

            # Subscribe to messages for history
            await self.system.broker.subscribe("#", app_state._on_message)

            # Create and start uvicorn server
            app = create_app(
                system_name=self.system.name,
                mode=self.system.mode,
                serve_ui=True,
            )

            config = uvicorn.Config(
                app,
                host=api_config.host,
                port=api_config.port,
                log_level="warning",
            )

            self._api_server = uvicorn.Server(config)

            # Start server in background
            asyncio.create_task(self._api_server.serve())

            print(f"API server: http://{api_config.host}:{api_config.port}")

        except ImportError:
            print("Warning: API dependencies not installed. Skipping API server.")
        except Exception as e:
            print(f"Warning: Failed to start API server: {e}")

    async def _stop_api_server(self) -> None:
        """Stop the API server."""
        if self._api_server is not None:
            self._api_server.should_exit = True
            await asyncio.sleep(0.5)  # Give server time to shutdown


async def run_system(config_path: str | Path, with_api: bool = True) -> None:
    """
    Convenience function to run a system from a config file.

    Args:
        config_path: Path to the YAML configuration file.
        with_api: Whether to start the API server.
    """
    runner = SystemRunner.from_config(config_path)
    await runner.run(with_api=with_api)
