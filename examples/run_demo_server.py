#!/usr/bin/env python3
"""
Demo Server for IoT SDK

Runs the FastAPI server with a simulated agriculture system.
The React UI can be started separately with `npm run dev` in the ui/ directory.

Run with: python examples/run_demo_server.py
"""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from iot_sdk.api.routes import router
from iot_sdk.api.state import app_state
from iot_sdk.core.broker import LocalBroker
from iot_sdk.simulation.engine import SimulationEngine, SimulationConfig
from iot_sdk.simulation.environment import EnvironmentConfig
from iot_sdk.sensors.soil_moisture import SoilMoistureSensor
from iot_sdk.sensors.temperature import TemperatureSensor
from iot_sdk.sensors.humidity import HumiditySensor
from iot_sdk.actuators.pump import Pump
from iot_sdk.processors.hysteresis import HysteresisController
from iot_sdk.processors.threshold import ThresholdProcessor


async def setup_agriculture_system(broker: LocalBroker, engine: SimulationEngine) -> list:
    """Set up the agriculture demo system components."""
    components = []

    # Soil moisture sensor
    soil_sensor = SoilMoistureSensor(
        {
            "id": "soil-sensor-1",
            "name": "Zone 1 Soil Moisture",
            "interval": 2.0,
            "topic": "sensors/soil/zone1",
            "zone": 0,
        },
        broker,
    )
    soil_sensor.set_external_value_source(engine)
    components.append(soil_sensor)

    # Temperature sensor
    temp_sensor = TemperatureSensor(
        {
            "id": "temp-sensor-1",
            "name": "Greenhouse Temperature",
            "interval": 3.0,
            "topic": "sensors/temperature",
        },
        broker,
    )
    temp_sensor.set_external_value_source(engine)
    components.append(temp_sensor)

    # Humidity sensor
    humidity_sensor = HumiditySensor(
        {
            "id": "humidity-sensor-1",
            "name": "Greenhouse Humidity",
            "interval": 3.0,
            "topic": "sensors/humidity",
        },
        broker,
    )
    humidity_sensor.set_external_value_source(engine)
    components.append(humidity_sensor)

    # Irrigation pump
    pump = Pump(
        {
            "id": "pump-1",
            "name": "Irrigation Pump",
            "status_topic": "actuators/pump/status",
            "command_topic": "actuators/pump/command",
            "zone": 0,
            "flow_rate": 10.0,
        },
        broker,
    )
    pump.set_external_state_handler(engine)
    components.append(pump)

    # Irrigation controller (hysteresis)
    irrigation_controller = HysteresisController(
        {
            "id": "irrigation-controller",
            "name": "Irrigation Controller",
            "input_topic": "sensors/soil/zone1",
            "output_topic": "actuators/pump/command",
            "target_actuator": "pump-1",
            "actuator_command_topic": "actuators/pump/command",
            "low_threshold": 35.0,
            "high_threshold": 55.0,
        },
        broker,
    )
    components.append(irrigation_controller)

    # Low moisture alert
    low_moisture_alert = ThresholdProcessor(
        {
            "id": "moisture-alert",
            "name": "Low Moisture Alert",
            "input_topic": "sensors/soil/zone1",
            "output_topic": "alerts/moisture",
            "threshold": 30.0,
            "comparison": "below",
            "alert_type": "low_moisture",
            "severity": "warning",
        },
        broker,
    )
    components.append(low_moisture_alert)

    # High temperature alert
    high_temp_alert = ThresholdProcessor(
        {
            "id": "temp-alert",
            "name": "High Temperature Alert",
            "input_topic": "sensors/temperature",
            "output_topic": "alerts/temperature",
            "threshold": 35.0,
            "comparison": "above",
            "alert_type": "high_temperature",
            "severity": "warning",
        },
        broker,
    )
    components.append(high_temp_alert)

    return components


def create_demo_app() -> FastAPI:
    """Create the demo FastAPI application."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        """Handle application startup and shutdown."""
        print("Starting IoT Demo Server...")

        # Create simulation config
        sim_config = SimulationConfig(
            time_scale=30.0,  # 30x speed
            tick_interval=0.1,
            environment=EnvironmentConfig(
                initial_hour=8.0,
                num_zones=1,
            ),
        )

        # Initialize app state with simulation
        await app_state.initialize(
            system_name="Smart Greenhouse Demo",
            mode="simulation",
            sim_config=sim_config,
        )

        # Set up agriculture components
        components = await setup_agriculture_system(
            app_state.broker,  # type: ignore
            app_state.simulation,  # type: ignore
        )

        # Register components with app state
        for comp in components:
            app_state.register_component(comp.id, comp)
            await comp.start()
            print(f"  Started: {comp.name}")

        # Start simulation
        await app_state.simulation.start()  # type: ignore
        print("  Simulation started at 30x speed")

        print("\nServer ready!")
        print("  API: http://localhost:8080/api")
        print("  UI:  Run 'cd ui && npm run dev' for development")
        print("")

        yield

        # Shutdown
        print("\nShutting down...")
        for comp in components:
            await comp.stop()
        await app_state.shutdown()
        print("Goodbye!")

    app = FastAPI(
        title="IoT SDK Demo",
        description="Demo server for the IoT Component SDK with simulated agriculture system",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS for development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API routes
    app.include_router(router, prefix="/api")

    return app


if __name__ == "__main__":
    app = create_demo_app()
    uvicorn.run(app, host="0.0.0.0", port=8080)
