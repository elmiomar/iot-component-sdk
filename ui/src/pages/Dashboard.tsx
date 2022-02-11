import { useState, useEffect } from 'react';
import { SystemOverview } from '../components/SystemOverview';
import { ComponentList } from '../components/ComponentList';
import { SensorChart } from '../components/SensorChart';
import { SimulationControls } from '../components/SimulationControls';
import { MessageInspector } from '../components/MessageInspector';
import { EnvironmentPanel } from '../components/EnvironmentPanel';
import { api } from '../utils/api';
import type { ComponentInfo } from '../types/api';

export function Dashboard() {
  const [sensors, setSensors] = useState<string[]>([]);
  const [selectedComponent, setSelectedComponent] = useState<ComponentInfo | null>(null);

  useEffect(() => {
    const fetchSensors = async () => {
      try {
        const data = await api.getSensors();
        setSensors(data.sensors);
      } catch (e) {
        // Sensors will be empty until simulation runs
      }
    };

    fetchSensors();
    const interval = setInterval(fetchSensors, 5000);
    return () => clearInterval(interval);
  }, []);

  // Determine chart colors based on sensor type
  const getSensorConfig = (sensorId: string) => {
    const id = sensorId.toLowerCase();
    if (id.includes('temp')) {
      return { color: '#ef4444', unit: '°C', title: 'Temperature', minY: 10, maxY: 40 };
    }
    if (id.includes('humid')) {
      return { color: '#3b82f6', unit: '%', title: 'Humidity', minY: 0, maxY: 100 };
    }
    if (id.includes('soil') || id.includes('moisture')) {
      return { color: '#22c55e', unit: '%', title: 'Soil Moisture', minY: 0, maxY: 100 };
    }
    return { color: '#6366f1', unit: '', title: sensorId };
  };

  return (
    <div className="min-h-screen bg-gray-100">
      {/* Header */}
      <header className="bg-white shadow-sm">
        <div className="max-w-7xl mx-auto px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold text-gray-900">IoT Dashboard</h1>
              <p className="text-sm text-gray-500">Smart Agriculture Monitoring System</p>
            </div>
            <div className="flex items-center gap-4">
              <span className="text-sm text-gray-500">
                {new Date().toLocaleDateString('en-US', {
                  weekday: 'long',
                  year: 'numeric',
                  month: 'long',
                  day: 'numeric',
                })}
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="max-w-7xl mx-auto px-4 py-6 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left column */}
          <div className="space-y-6">
            <SystemOverview />
            <SimulationControls />
            <EnvironmentPanel />
          </div>

          {/* Middle column */}
          <div className="lg:col-span-2 space-y-6">
            {/* Sensor charts */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {sensors.length > 0 ? (
                sensors.slice(0, 4).map((sensorId) => {
                  const config = getSensorConfig(sensorId);
                  return (
                    <SensorChart
                      key={sensorId}
                      sensorId={sensorId}
                      title={config.title}
                      color={config.color}
                      unit={config.unit}
                      minY={config.minY}
                      maxY={config.maxY}
                    />
                  );
                })
              ) : (
                <div className="col-span-2 bg-white rounded-lg shadow-md p-8 text-center text-gray-500">
                  <p>No sensor data available yet.</p>
                  <p className="text-sm mt-2">Start the simulation to see sensor readings.</p>
                </div>
              )}
            </div>

            {/* Component list */}
            <ComponentList onSelectComponent={setSelectedComponent} />

            {/* Message inspector */}
            <MessageInspector />
          </div>
        </div>
      </main>

      {/* Selected component modal */}
      {selectedComponent && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50"
          onClick={() => setSelectedComponent(null)}
        >
          <div
            className="bg-white rounded-lg shadow-xl max-w-lg w-full p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="text-xl font-bold mb-4">{selectedComponent.name}</h2>
            <dl className="space-y-2">
              <div className="flex justify-between">
                <dt className="text-gray-600">ID</dt>
                <dd className="font-mono text-sm">{selectedComponent.id}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-600">Type</dt>
                <dd>{selectedComponent.component_type}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-600">State</dt>
                <dd>{selectedComponent.state}</dd>
              </div>
            </dl>
            <div className="mt-4">
              <h3 className="text-sm font-medium text-gray-600 mb-2">Configuration</h3>
              <pre className="bg-gray-50 p-3 rounded text-xs overflow-x-auto">
                {JSON.stringify(selectedComponent.config, null, 2)}
              </pre>
            </div>
            <button
              onClick={() => setSelectedComponent(null)}
              className="mt-4 w-full py-2 bg-gray-100 text-gray-800 rounded-lg hover:bg-gray-200 transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
