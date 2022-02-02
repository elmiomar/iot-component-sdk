"""FastAPI application factory for IoT SDK Web UI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from iot_sdk.api.routes import router
from iot_sdk.api.state import app_state
from iot_sdk.simulation.engine import SimulationConfig
from iot_sdk.simulation.environment import EnvironmentConfig


def create_app(
    system_name: str = "IoT System",
    mode: str = "simulation",
    sim_config: SimulationConfig | None = None,
    serve_ui: bool = True,
    ui_path: str | None = None,
) -> FastAPI:
    """
    Create and configure the FastAPI application.

    Args:
        system_name: Name of the IoT system.
        mode: Operating mode (simulation, hardware, hybrid).
        sim_config: Simulation configuration (optional).
        serve_ui: Whether to serve the React UI.
        ui_path: Path to the UI build directory.

    Returns:
        Configured FastAPI application.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        """Handle application startup and shutdown."""
        # Startup
        default_sim_config = sim_config
        if default_sim_config is None and mode in ("simulation", "hybrid"):
            default_sim_config = SimulationConfig(
                time_scale=10.0,
                tick_interval=0.1,
                environment=EnvironmentConfig(
                    initial_hour=8.0,
                    num_zones=1,
                ),
            )

        await app_state.initialize(
            system_name=system_name,
            mode=mode,
            sim_config=default_sim_config,
        )

        yield

        # Shutdown
        await app_state.shutdown()

    app = FastAPI(
        title="IoT SDK API",
        description="REST API and WebSocket interface for the IoT Component SDK",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Add CORS middleware for development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # In production, restrict this
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API routes
    app.include_router(router, prefix="/api")

    # Serve static UI files if enabled
    if serve_ui:
        # Default UI path is relative to this file
        if ui_path is None:
            # Check multiple possible locations
            possible_paths = [
                Path(__file__).parent.parent.parent.parent.parent / "ui" / "dist",
                Path(__file__).parent.parent.parent.parent.parent / "ui" / "build",
                Path.cwd() / "ui" / "dist",
                Path.cwd() / "ui" / "build",
            ]
            for path in possible_paths:
                if path.exists():
                    ui_path = str(path)
                    break

        if ui_path and Path(ui_path).exists():
            # Serve static files
            app.mount("/assets", StaticFiles(directory=Path(ui_path) / "assets"), name="assets")

            # Serve index.html for all non-API routes (SPA support)
            @app.get("/{full_path:path}")
            async def serve_spa(full_path: str) -> FileResponse:
                """Serve the SPA index.html for client-side routing."""
                index_path = Path(ui_path) / "index.html"
                if index_path.exists():
                    return FileResponse(index_path)
                return FileResponse(Path(ui_path) / "index.html")

    return app


def run_server(
    host: str = "0.0.0.0",
    port: int = 8080,
    system_name: str = "IoT System",
    mode: str = "simulation",
    sim_config: SimulationConfig | None = None,
    reload: bool = False,
) -> None:
    """
    Run the API server.

    Args:
        host: Host to bind to.
        port: Port to bind to.
        system_name: Name of the IoT system.
        mode: Operating mode.
        sim_config: Simulation configuration.
        reload: Enable auto-reload for development.
    """
    import uvicorn

    # Store config in environment for the app factory
    import os
    os.environ["IOT_SDK_SYSTEM_NAME"] = system_name
    os.environ["IOT_SDK_MODE"] = mode

    uvicorn.run(
        "iot_sdk.api.app:create_app",
        host=host,
        port=port,
        reload=reload,
        factory=True,
    )


if __name__ == "__main__":
    run_server()
