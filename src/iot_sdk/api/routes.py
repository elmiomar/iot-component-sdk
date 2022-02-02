"""API routes for the IoT SDK Web UI."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from iot_sdk.api.models import (
    ActuatorCommand,
    ComponentInfo,
    ComponentListResponse,
    FaultInjectRequest,
    MessageHistoryResponse,
    MessageRecord,
    SensorHistoryResponse,
    SensorReading,
    SimulationControlRequest,
    SimulationState,
    SystemState,
    ThresholdUpdate,
)
from iot_sdk.api.state import app_state
from iot_sdk.api.websocket import manager as ws_manager
from iot_sdk.core.message import create_actuator_command

router = APIRouter()


# ============== System Routes ==============


@router.get("/system", response_model=SystemState)
async def get_system_state() -> SystemState:
    """Get overall system state."""
    return SystemState(
        name=app_state.system_name,
        mode=app_state.mode,
        running=app_state.running,
        uptime_seconds=app_state.uptime_seconds,
        component_count=len(app_state.get_all_components()),
        message_count=app_state.message_count,
        error_count=app_state.error_count,
    )


# ============== Component Routes ==============


@router.get("/components", response_model=ComponentListResponse)
async def list_components() -> ComponentListResponse:
    """List all registered components."""
    components = app_state.get_all_components()
    component_infos = []

    for comp_id, comp in components.items():
        # Convert config to dict if it's a Pydantic model
        config = getattr(comp, "config", {})
        if hasattr(config, "model_dump"):
            config = config.model_dump()
        elif not isinstance(config, dict):
            config = {}

        info = ComponentInfo(
            id=comp_id,
            name=getattr(comp, "name", comp_id),
            component_type=getattr(comp, "component_type", "unknown"),
            state=getattr(comp, "state", "unknown"),
            config=config,
            last_heartbeat=getattr(comp, "last_heartbeat", None),
            metrics=getattr(comp, "metrics", {}),
        )
        component_infos.append(info)

    return ComponentListResponse(components=component_infos, total=len(component_infos))


@router.get("/components/{component_id}", response_model=ComponentInfo)
async def get_component(component_id: str) -> ComponentInfo:
    """Get a specific component by ID."""
    comp = app_state.get_component(component_id)
    if comp is None:
        raise HTTPException(status_code=404, detail=f"Component {component_id} not found")

    # Convert config to dict if it's a Pydantic model
    config = getattr(comp, "config", {})
    if hasattr(config, "model_dump"):
        config = config.model_dump()
    elif not isinstance(config, dict):
        config = {}

    return ComponentInfo(
        id=component_id,
        name=getattr(comp, "name", component_id),
        component_type=getattr(comp, "component_type", "unknown"),
        state=getattr(comp, "state", "unknown"),
        config=config,
        last_heartbeat=getattr(comp, "last_heartbeat", None),
        metrics=getattr(comp, "metrics", {}),
    )


@router.post("/components/{component_id}/command")
async def send_component_command(component_id: str, command: ActuatorCommand) -> dict[str, Any]:
    """Send a command to an actuator component."""
    comp = app_state.get_component(component_id)
    if comp is None:
        raise HTTPException(status_code=404, detail=f"Component {component_id} not found")

    if app_state.broker is None:
        raise HTTPException(status_code=500, detail="Broker not initialized")

    # Create and publish actuator command
    msg = create_actuator_command(
        source="api",
        target=component_id,
        topic=f"actuators/{component_id}/command",
        action=command.action,
        state=command.state,
        parameters=command.parameters,
    )

    await app_state.broker.publish(msg)

    return {"status": "command_sent", "command_id": msg.id}


@router.post("/components/{component_id}/thresholds")
async def update_thresholds(component_id: str, thresholds: ThresholdUpdate) -> dict[str, Any]:
    """Update thresholds for a hysteresis controller."""
    comp = app_state.get_component(component_id)
    if comp is None:
        raise HTTPException(status_code=404, detail=f"Component {component_id} not found")

    if not hasattr(comp, "set_thresholds"):
        raise HTTPException(status_code=400, detail="Component does not support threshold updates")

    try:
        comp.set_thresholds(thresholds.low_threshold, thresholds.high_threshold)
        return {
            "status": "updated",
            "low_threshold": thresholds.low_threshold,
            "high_threshold": thresholds.high_threshold,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============== Simulation Routes ==============


@router.get("/simulation", response_model=SimulationState)
async def get_simulation_state() -> SimulationState:
    """Get simulation engine state."""
    if app_state.simulation is None:
        return SimulationState(
            running=False,
            paused=False,
            time_scale=1.0,
            elapsed_hours=0.0,
            tick_count=0,
            environment={},
            active_faults=[],
        )

    state = app_state.simulation.get_state()
    return SimulationState(
        running=app_state.simulation.running,
        paused=app_state.simulation.paused,
        time_scale=state.get("time_scale", 1.0),
        elapsed_hours=state.get("elapsed_hours", 0.0),
        tick_count=state.get("tick_count", 0),
        environment=state.get("environment", {}),
        active_faults=state.get("active_faults", []),
    )


@router.post("/simulation/control")
async def control_simulation(request: SimulationControlRequest) -> dict[str, Any]:
    """Control the simulation engine."""
    if app_state.simulation is None:
        raise HTTPException(status_code=400, detail="Simulation not available")

    action = request.action.lower()

    if action == "start":
        await app_state.simulation.start()
        return {"status": "started"}
    elif action == "stop":
        await app_state.simulation.stop()
        return {"status": "stopped"}
    elif action == "pause":
        app_state.simulation.pause()
        return {"status": "paused"}
    elif action == "resume":
        app_state.simulation.resume()
        return {"status": "resumed"}
    elif action == "reset":
        app_state.simulation.reset()
        return {"status": "reset"}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown action: {action}")


@router.post("/simulation/fault")
async def inject_fault(request: FaultInjectRequest) -> dict[str, Any]:
    """Inject a fault into the simulation."""
    if app_state.simulation is None:
        raise HTTPException(status_code=400, detail="Simulation not available")

    try:
        fault = app_state.simulation.inject_fault(
            fault_type=request.fault_type,
            target=request.target,
            duration=request.duration_seconds,
            **request.parameters,
        )
        return {
            "status": "fault_injected",
            "fault_id": fault.id,
            "fault_type": fault.fault_type,
            "target": fault.target,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/simulation/fault/{fault_id}")
async def clear_fault(fault_id: str) -> dict[str, Any]:
    """Clear a specific fault."""
    if app_state.simulation is None:
        raise HTTPException(status_code=400, detail="Simulation not available")

    if app_state.simulation.clear_fault(fault_id):
        return {"status": "fault_cleared", "fault_id": fault_id}
    else:
        raise HTTPException(status_code=404, detail=f"Fault {fault_id} not found")


# ============== Message History Routes ==============


@router.get("/messages", response_model=MessageHistoryResponse)
async def get_messages(
    limit: int = 100,
    offset: int = 0,
    topic: str | None = None,
    type: str | None = None,
) -> MessageHistoryResponse:
    """Get message history with optional filtering."""
    messages, total, has_more = app_state.get_message_history(
        limit=limit,
        offset=offset,
        topic_filter=topic,
        type_filter=type,
    )

    records = [
        MessageRecord(
            id=m["id"],
            type=m["type"],
            source=m["source"],
            topic=m["topic"],
            timestamp=datetime.fromisoformat(m["timestamp"]),
            payload=m["payload"],
            correlation_id=m.get("correlation_id"),
        )
        for m in messages
    ]

    return MessageHistoryResponse(messages=records, total=total, has_more=has_more)


# ============== Sensor Data Routes ==============


@router.get("/sensors")
async def list_sensors() -> dict[str, Any]:
    """List all sensors with readings."""
    sensor_ids = app_state.get_all_sensor_ids()
    return {"sensors": sensor_ids, "total": len(sensor_ids)}


@router.get("/sensors/{sensor_id}/history", response_model=SensorHistoryResponse)
async def get_sensor_history(sensor_id: str, limit: int = 100) -> SensorHistoryResponse:
    """Get sensor reading history."""
    readings = app_state.get_sensor_history(sensor_id, limit)

    sensor_readings = [
        SensorReading(
            timestamp=datetime.fromisoformat(r["timestamp"]),
            value=r["value"],
            unit=r["unit"],
            sensor_id=r["sensor_id"],
        )
        for r in readings
    ]

    return SensorHistoryResponse(
        sensor_id=sensor_id,
        readings=sensor_readings,
        start_time=sensor_readings[-1].timestamp if sensor_readings else None,
        end_time=sensor_readings[0].timestamp if sensor_readings else None,
    )


# ============== WebSocket Endpoint ==============


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time updates."""
    await ws_manager.connect(websocket)
    try:
        # Send initial state
        await ws_manager.send_to(
            websocket,
            "connected",
            {
                "system_name": app_state.system_name,
                "mode": app_state.mode,
                "running": app_state.running,
            },
        )

        # Keep connection alive and handle incoming messages
        while True:
            try:
                data = await websocket.receive_text()
                # Handle any client messages (e.g., subscribe to specific topics)
                # For now, just echo back
                await ws_manager.send_to(websocket, "ack", {"received": data})
            except WebSocketDisconnect:
                break
    finally:
        await ws_manager.disconnect(websocket)
