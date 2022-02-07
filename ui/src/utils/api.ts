// API utility functions

const API_BASE = '/api';

export async function fetchApi<T>(
  endpoint: string,
  options?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export const api = {
  // System
  getSystem: () => fetchApi<import('../types/api').SystemState>('/system'),

  // Components
  getComponents: () => fetchApi<import('../types/api').ComponentListResponse>('/components'),
  getComponent: (id: string) => fetchApi<import('../types/api').ComponentInfo>(`/components/${id}`),
  sendCommand: (id: string, command: { action: string; state?: string; parameters?: Record<string, unknown> }) =>
    fetchApi<{ status: string; command_id: string }>(`/components/${id}/command`, {
      method: 'POST',
      body: JSON.stringify(command),
    }),
  updateThresholds: (id: string, low: number, high: number) =>
    fetchApi<{ status: string }>(`/components/${id}/thresholds`, {
      method: 'POST',
      body: JSON.stringify({ low_threshold: low, high_threshold: high }),
    }),

  // Simulation
  getSimulation: () => fetchApi<import('../types/api').SimulationState>('/simulation'),
  controlSimulation: (action: string, timeScale?: number) =>
    fetchApi<{ status: string }>('/simulation/control', {
      method: 'POST',
      body: JSON.stringify({ action, time_scale: timeScale }),
    }),
  injectFault: (faultType: string, target: string, durationSeconds?: number, parameters?: Record<string, unknown>) =>
    fetchApi<{ status: string; fault_id: string }>('/simulation/fault', {
      method: 'POST',
      body: JSON.stringify({
        fault_type: faultType,
        target,
        duration_seconds: durationSeconds,
        parameters: parameters || {},
      }),
    }),
  clearFault: (faultId: string) =>
    fetchApi<{ status: string }>(`/simulation/fault/${faultId}`, {
      method: 'DELETE',
    }),

  // Messages
  getMessages: (params?: { limit?: number; offset?: number; topic?: string; type?: string }) => {
    const query = new URLSearchParams();
    if (params?.limit) query.set('limit', params.limit.toString());
    if (params?.offset) query.set('offset', params.offset.toString());
    if (params?.topic) query.set('topic', params.topic);
    if (params?.type) query.set('type', params.type);
    const queryStr = query.toString();
    return fetchApi<import('../types/api').MessageHistoryResponse>(`/messages${queryStr ? `?${queryStr}` : ''}`);
  },

  // Sensors
  getSensors: () => fetchApi<{ sensors: string[]; total: number }>('/sensors'),
  getSensorHistory: (sensorId: string, limit?: number) =>
    fetchApi<import('../types/api').SensorHistoryResponse>(
      `/sensors/${sensorId}/history${limit ? `?limit=${limit}` : ''}`
    ),
};
