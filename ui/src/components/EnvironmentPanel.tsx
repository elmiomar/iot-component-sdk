import { useEffect, useState } from 'react';
import { Sun, Moon, Thermometer, Droplets, CloudRain } from 'lucide-react';
import { api } from '../utils/api';
import type { EnvironmentState } from '../types/api';
import { Card } from './Card';

export function EnvironmentPanel() {
  const [environment, setEnvironment] = useState<EnvironmentState | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchEnvironment = async () => {
      try {
        const simulation = await api.getSimulation();
        if (simulation.environment) {
          setEnvironment(simulation.environment as unknown as EnvironmentState);
        }
      } catch (e) {
        console.error('Failed to fetch environment:', e);
      } finally {
        setLoading(false);
      }
    };

    fetchEnvironment();
    const interval = setInterval(fetchEnvironment, 1000);
    return () => clearInterval(interval);
  }, []);

  if (loading || !environment) {
    return (
      <Card title="Environment">
        <div className="animate-pulse space-y-3">
          <div className="h-8 bg-gray-200 rounded"></div>
          <div className="h-8 bg-gray-200 rounded"></div>
        </div>
      </Card>
    );
  }

  const hours = environment.time_hours || 0;
  const isDaytime = hours >= 6 && hours < 20;
  const temp = environment.temperature?.temperature || 0;
  const humidity = environment.humidity?.humidity || 0;
  const soilMoisture = environment.soil_zones?.[0]?.moisture || 0;
  const isIrrigating = environment.soil_zones?.[0]?.is_irrigating || false;

  // Format time as HH:MM
  const formatTime = (h: number) => {
    const hours = Math.floor(h % 24);
    const minutes = Math.floor((h % 1) * 60);
    return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}`;
  };

  return (
    <Card title="Environment">
      <div className="space-y-4">
        {/* Time of day */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {isDaytime ? (
              <Sun className="text-yellow-500" size={24} />
            ) : (
              <Moon className="text-blue-400" size={24} />
            )}
            <span className="text-gray-600">Time</span>
          </div>
          <span className="text-2xl font-mono">{formatTime(hours)}</span>
        </div>

        {/* Temperature */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Thermometer className="text-red-500" size={20} />
            <span className="text-gray-600">Temperature</span>
          </div>
          <span className="text-xl font-semibold">{temp.toFixed(1)}°C</span>
        </div>

        {/* Humidity */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Droplets className="text-blue-500" size={20} />
            <span className="text-gray-600">Humidity</span>
          </div>
          <span className="text-xl font-semibold">{humidity.toFixed(0)}%</span>
        </div>

        {/* Soil Moisture */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CloudRain className="text-green-600" size={20} />
            <span className="text-gray-600">Soil Moisture</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xl font-semibold">{soilMoisture.toFixed(1)}%</span>
            {isIrrigating && (
              <span className="px-2 py-0.5 text-xs bg-blue-100 text-blue-800 rounded animate-pulse">
                Irrigating
              </span>
            )}
          </div>
        </div>

        {/* Soil moisture bar */}
        <div className="pt-2">
          <div className="h-3 bg-gray-200 rounded-full overflow-hidden">
            <div
              className={`h-full transition-all duration-500 ${
                soilMoisture < 30
                  ? 'bg-red-500'
                  : soilMoisture < 50
                    ? 'bg-yellow-500'
                    : 'bg-green-500'
              }`}
              style={{ width: `${Math.min(soilMoisture, 100)}%` }}
            />
          </div>
          <div className="flex justify-between text-xs text-gray-400 mt-1">
            <span>Dry</span>
            <span>Optimal</span>
            <span>Wet</span>
          </div>
        </div>
      </div>
    </Card>
  );
}
