// API Types matching the Python Pydantic models

export interface ComponentInfo {
  id: string;
  name: string;
  component_type: string;
  state: string;
  config: Record<string, unknown>;
  last_heartbeat: string | null;
  metrics: Record<string, unknown>;
}

export interface ComponentListResponse {
  components: ComponentInfo[];
  total: number;
}

export interface SystemState {
  name: string;
  mode: string;
  running: boolean;
  uptime_seconds: number;
  component_count: number;
  message_count: number;
  error_count: number;
}

export interface SimulationState {
  running: boolean;
  paused: boolean;
  time_scale: number;
  elapsed_hours: number;
  tick_count: number;
  environment: Record<string, unknown>;
  active_faults: FaultInfo[];
}

export interface FaultInfo {
  id: string;
  fault_type: string;
  target: string;
  start_time: string;
  duration: number | null;
  parameters: Record<string, unknown>;
}

export interface MessageRecord {
  id: string;
  type: string;
  source: string;
  topic: string;
  timestamp: string;
  payload: Record<string, unknown>;
  correlation_id: string | null;
}

export interface MessageHistoryResponse {
  messages: MessageRecord[];
  total: number;
  has_more: boolean;
}

export interface SensorReading {
  timestamp: string;
  value: number;
  unit: string;
  sensor_id: string;
}

export interface SensorHistoryResponse {
  sensor_id: string;
  readings: SensorReading[];
  start_time: string | null;
  end_time: string | null;
}

export interface WebSocketMessage {
  type: string;
  data: Record<string, unknown>;
  timestamp: string;
}

// Environment state from simulation
export interface EnvironmentState {
  time_hours: number;
  temperature: {
    temperature: number;
    base: number;
    amplitude: number;
  };
  humidity: {
    humidity: number;
    base: number;
  };
  soil_zones: Array<{
    moisture: number;
    is_irrigating: boolean;
  }>;
}
