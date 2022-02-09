import { useEffect, useState } from 'react';
import { Play, Pause, Square, RotateCcw, Zap, Clock } from 'lucide-react';
import { api } from '../utils/api';
import type { SimulationState } from '../types/api';
import { Card } from './Card';
import { StatusBadge } from './StatusBadge';

export function SimulationControls() {
  const [simulation, setSimulation] = useState<SimulationState | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  useEffect(() => {
    const fetchSimulation = async () => {
      try {
        const data = await api.getSimulation();
        setSimulation(data);
      } catch (e) {
        console.error('Failed to fetch simulation state:', e);
      } finally {
        setLoading(false);
      }
    };

    fetchSimulation();
    const interval = setInterval(fetchSimulation, 1000);
    return () => clearInterval(interval);
  }, []);

  const handleAction = async (action: string) => {
    setActionLoading(true);
    try {
      await api.controlSimulation(action);
      // Refresh state
      const data = await api.getSimulation();
      setSimulation(data);
    } catch (e) {
      console.error(`Failed to ${action} simulation:`, e);
    } finally {
      setActionLoading(false);
    }
  };

  if (loading || !simulation) {
    return (
      <Card title="Simulation Controls">
        <div className="animate-pulse space-y-3">
          <div className="h-8 bg-gray-200 rounded"></div>
          <div className="h-8 bg-gray-200 rounded"></div>
        </div>
      </Card>
    );
  }

  const formatSimTime = (hours: number) => {
    const h = Math.floor(hours);
    const m = Math.floor((hours - h) * 60);
    return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}`;
  };

  return (
    <Card title="Simulation Controls">
      <div className="space-y-4">
        {/* Status */}
        <div className="flex items-center justify-between">
          <span className="text-gray-600">Status</span>
          <StatusBadge
            status={simulation.running ? (simulation.paused ? 'paused' : 'running') : 'stopped'}
          />
        </div>

        {/* Time scale */}
        <div className="flex items-center justify-between">
          <span className="text-gray-600 flex items-center gap-1">
            <Clock size={16} />
            Time Scale
          </span>
          <span className="font-semibold">{simulation.time_scale}x</span>
        </div>

        {/* Simulation time */}
        <div className="flex items-center justify-between">
          <span className="text-gray-600">Sim Time</span>
          <span className="font-mono text-lg">{formatSimTime(simulation.elapsed_hours)}</span>
        </div>

        {/* Tick count */}
        <div className="flex items-center justify-between">
          <span className="text-gray-600">Ticks</span>
          <span className="font-mono">{simulation.tick_count.toLocaleString()}</span>
        </div>

        {/* Control buttons */}
        <div className="flex gap-2 pt-4 border-t border-gray-100">
          {!simulation.running ? (
            <button
              onClick={() => handleAction('start')}
              disabled={actionLoading}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-green-500 text-white rounded-lg hover:bg-green-600 disabled:opacity-50 transition-colors"
            >
              <Play size={18} />
              Start
            </button>
          ) : simulation.paused ? (
            <button
              onClick={() => handleAction('resume')}
              disabled={actionLoading}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-green-500 text-white rounded-lg hover:bg-green-600 disabled:opacity-50 transition-colors"
            >
              <Play size={18} />
              Resume
            </button>
          ) : (
            <button
              onClick={() => handleAction('pause')}
              disabled={actionLoading}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-yellow-500 text-white rounded-lg hover:bg-yellow-600 disabled:opacity-50 transition-colors"
            >
              <Pause size={18} />
              Pause
            </button>
          )}

          <button
            onClick={() => handleAction('stop')}
            disabled={actionLoading || !simulation.running}
            className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 disabled:opacity-50 transition-colors"
          >
            <Square size={18} />
            Stop
          </button>

          <button
            onClick={() => handleAction('reset')}
            disabled={actionLoading}
            className="flex items-center justify-center gap-2 px-3 py-2 bg-gray-500 text-white rounded-lg hover:bg-gray-600 disabled:opacity-50 transition-colors"
          >
            <RotateCcw size={18} />
          </button>
        </div>

        {/* Active faults */}
        {simulation.active_faults.length > 0 && (
          <div className="pt-4 border-t border-gray-100">
            <div className="text-sm font-medium text-gray-600 mb-2 flex items-center gap-1">
              <Zap size={14} className="text-yellow-500" />
              Active Faults
            </div>
            <div className="space-y-1">
              {simulation.active_faults.map((fault) => (
                <div
                  key={fault.id}
                  className="text-sm bg-yellow-50 text-yellow-800 px-2 py-1 rounded"
                >
                  {fault.fault_type} on {fault.target}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
