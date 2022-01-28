"""Pydantic models for API requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ComponentInfo(BaseModel):
    """Component information for API responses."""

    id: str
    name: str
    component_type: str
    state: str
    config: dict[str, Any] = Field(default_factory=dict)
    last_heartbeat: datetime | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)


class ComponentListResponse(BaseModel):
    """Response for listing components."""

    components: list[ComponentInfo]
    total: int


class SystemState(BaseModel):
    """Overall system state."""

    name: str
    mode: str  # simulation, hardware, hybrid
    running: bool
    uptime_seconds: float
    component_count: int
    message_count: int
    error_count: int


class SimulationState(BaseModel):
    """Simulation engine state."""

    running: bool
    paused: bool
    time_scale: float
    elapsed_hours: float
    tick_count: int
    environment: dict[str, Any] = Field(default_factory=dict)
    active_faults: list[dict[str, Any]] = Field(default_factory=list)


class SimulationControlRequest(BaseModel):
    """Request to control simulation."""

    action: str  # start, stop, pause, resume, reset
    time_scale: float | None = None


class FaultInjectRequest(BaseModel):
    """Request to inject a fault."""

    fault_type: str  # sensor_stuck, actuator_stuck_on, actuator_stuck_off, sensor_drift, communication_delay
    target: str  # Component ID
    duration_seconds: float | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class MessageRecord(BaseModel):
    """A recorded message for the message inspector."""

    id: str
    type: str
    source: str
    topic: str
    timestamp: datetime
    payload: dict[str, Any]
    correlation_id: str | None = None


class MessageHistoryResponse(BaseModel):
    """Response for message history."""

    messages: list[MessageRecord]
    total: int
    has_more: bool


class SensorReading(BaseModel):
    """A sensor reading data point."""

    timestamp: datetime
    value: float
    unit: str
    sensor_id: str


class SensorHistoryResponse(BaseModel):
    """Response for sensor reading history."""

    sensor_id: str
    readings: list[SensorReading]
    start_time: datetime | None = None
    end_time: datetime | None = None


class ActuatorCommand(BaseModel):
    """Command to send to an actuator."""

    action: str  # set_state, toggle
    state: str | None = None  # on, off
    parameters: dict[str, Any] = Field(default_factory=dict)


class ThresholdUpdate(BaseModel):
    """Update thresholds for a hysteresis controller."""

    low_threshold: float
    high_threshold: float


class WebSocketMessage(BaseModel):
    """Message format for WebSocket communication."""

    type: str  # sensor_reading, actuator_status, alert, system_state, simulation_state
    data: dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
