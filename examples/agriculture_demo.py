#!/usr/bin/env python3
"""
Agriculture System Demo

Demonstrates the IoT SDK with a simulated smart greenhouse:
- Soil moisture sensor
- Temperature and humidity sensors
- Irrigation pump with hysteresis control
- Alerts for critical conditions

Run with: python examples/agriculture_demo.py
"""

import asyncio
from datetime import datetime

from iot_sdk.core.broker import LocalBroker
from iot_sdk.core.message import Message, MessageType
from iot_sdk.simulation.engine import SimulationEngine, SimulationConfig
from iot_sdk.simulation.environment import EnvironmentConfig
from iot_sdk.sensors.soil_moisture import SoilMoistureSensor
from iot_sdk.sensors.temperature import TemperatureSensor
from iot_sdk.sensors.humidity import HumiditySensor
from iot_sdk.actuators.pump import Pump
from iot_sdk.processors.hysteresis import HysteresisController
from iot_sdk.processors.threshold import ThresholdProcessor


async def main() -> None:
    """Run the agriculture demo."""
    print("=" * 60)
    print("Smart Greenhouse Demo")
    print("=" * 60)
    print()

    # Create broker
    broker = LocalBroker()
    await broker.connect()

    # Create simulation engine
    sim_config = SimulationConfig(
        time_scale=60.0,  # 1 minute = 1 hour in simulation
        tick_interval=1.0,  # Tick every sim second
        environment=EnvironmentConfig(
            initial_hour=6.0,  # Start at 6 AM
            num_zones=1,
        ),
    )
    engine = SimulationEngine(sim_config)

    # Create components
    soil_sensor = SoilMoistureSensor({
        "id": "soil-sensor-1",
        "name": "Zone 1 Soil Moisture",
        "interval": 5.0,  # Read every 5 sim seconds
        "topic": "sensors/soil/zone1",
        "zone": 0,
    }, broker)

    temp_sensor = TemperatureSensor({
        "id": "temp-sensor-1",
        "name": "Greenhouse Temperature",
        "interval": 10.0,
        "topic": "sensors/temperature",
    }, broker)

    humidity_sensor = HumiditySensor({
        "id": "humidity-sensor-1",
        "name": "Greenhouse Humidity",
        "interval": 10.0,
        "topic": "sensors/humidity",
    }, broker)

    pump = Pump({
        "id": "pump-1",
        "name": "Irrigation Pump",
        "status_topic": "actuators/pump/status",
        "command_topic": "actuators/pump/command",
        "zone": 0,
        "flow_rate": 10.0,
    }, broker)

    irrigation_controller = HysteresisController({
        "id": "irrigation-controller",
        "name": "Irrigation Controller",
        "input_topic": "sensors/soil/zone1",
        "output_topic": "actuators/pump/command",
        "target_actuator": "pump-1",
        "actuator_command_topic": "actuators/pump/command",
        "low_threshold": 35.0,
        "high_threshold": 55.0,
    }, broker)

    low_moisture_alert = ThresholdProcessor({
        "id": "moisture-alert",
        "name": "Low Moisture Alert",
        "input_topic": "sensors/soil/zone1",
        "output_topic": "alerts/moisture",
        "threshold": 30.0,
        "comparison": "below",
        "alert_type": "low_moisture",
        "severity": "warning",
    }, broker)

    # Connect sensors to simulation engine
    soil_sensor.set_external_value_source(engine)
    temp_sensor.set_external_value_source(engine)
    humidity_sensor.set_external_value_source(engine)

    # Connect actuators to simulation engine
    pump.set_external_state_handler(engine)

    # Message monitor
    message_log: list[str] = []

    def log_message(msg: Message) -> None:
        """Log messages for display."""
        if msg.type == MessageType.SENSOR_READING:
            value = msg.payload.get("value", "?")
            unit = msg.payload.get("unit", "")
            message_log.append(f"  {msg.source}: {value:.1f} {unit}")
        elif msg.type == MessageType.ACTUATOR_STATUS:
            state = msg.payload.get("state", "?")
            message_log.append(f"  {msg.source}: {state}")
        elif msg.type == MessageType.ACTUATOR_COMMAND:
            state = msg.payload.get("state", "?")
            message_log.append(f"  -> {msg.target}: {state}")
        elif msg.type == MessageType.ALERT_TRIGGERED:
            message_log.append(f"  ALERT: {msg.payload.get('message', '?')}")

    await broker.subscribe("sensors/#", log_message)
    await broker.subscribe("actuators/#", log_message)
    await broker.subscribe("alerts/#", log_message)

    # Start components
    components = [
        soil_sensor,
        temp_sensor,
        humidity_sensor,
        pump,
        irrigation_controller,
        low_moisture_alert,
    ]

    for component in components:
        await component.start()
        print(f"Started: {component.name}")

    print()
    print("Running simulation... (Ctrl+C to stop)")
    print("-" * 60)

    # Start simulation
    await engine.start()

    # Run for a while, printing status
    try:
        for i in range(30):  # Run for 30 iterations
            await asyncio.sleep(2)  # Real seconds

            # Get simulation state
            state = engine.get_state()
            env = state["environment"]
            time_h = env["time_hours"]
            temp = env["temperature"]["temperature"]
            humidity = env["humidity"]["humidity"]
            soil = env["soil_zones"][0]["moisture"]
            irrigating = env["soil_zones"][0]["is_irrigating"]

            # Clear and print status
            print(f"\nSim Time: {time_h:.1f}h | "
                  f"Temp: {temp:.1f}°C | "
                  f"Humidity: {humidity:.0f}% | "
                  f"Soil: {soil:.1f}% | "
                  f"Pump: {'ON' if irrigating else 'OFF'}")

            # Print recent messages
            if message_log:
                for msg in message_log[-5:]:
                    print(msg)
                message_log.clear()

    except KeyboardInterrupt:
        print("\n\nStopping...")

    # Cleanup
    await engine.stop()
    for component in components:
        await component.stop()
    await broker.disconnect()

    print("\nDemo complete!")


if __name__ == "__main__":
    asyncio.run(main())
