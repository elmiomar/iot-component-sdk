import { useEffect, useState } from 'react';
import { Cpu, MessageSquare, AlertTriangle, Clock } from 'lucide-react';
import { api } from '../utils/api';
import type { SystemState } from '../types/api';
import { Card } from './Card';
import { StatusBadge } from './StatusBadge';

function formatUptime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);

  if (hours > 0) {
    return `${hours}h ${minutes}m ${secs}s`;
  }
  if (minutes > 0) {
    return `${minutes}m ${secs}s`;
  }
  return `${secs}s`;
}

export function SystemOverview() {
  const [system, setSystem] = useState<SystemState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchSystem = async () => {
      try {
        const data = await api.getSystem();
        setSystem(data);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to fetch system state');
      } finally {
        setLoading(false);
      }
    };

    fetchSystem();
    const interval = setInterval(fetchSystem, 2000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <Card title="System Overview">
        <div className="animate-pulse space-y-3">
          <div className="h-4 bg-gray-200 rounded w-3/4"></div>
          <div className="h-4 bg-gray-200 rounded w-1/2"></div>
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card title="System Overview">
        <div className="text-red-500 flex items-center gap-2">
          <AlertTriangle size={20} />
          <span>{error}</span>
        </div>
      </Card>
    );
  }

  if (!system) return null;

  return (
    <Card title="System Overview">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-gray-600">System Name</span>
          <span className="font-semibold">{system.name}</span>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-gray-600">Status</span>
          <StatusBadge status={system.running ? 'running' : 'stopped'} />
        </div>

        <div className="flex items-center justify-between">
          <span className="text-gray-600">Mode</span>
          <span className="px-2 py-1 bg-blue-100 text-blue-800 rounded text-sm font-medium">
            {system.mode}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-4 pt-4 border-t border-gray-100">
          <div className="flex items-center gap-2">
            <Clock className="text-gray-400" size={18} />
            <div>
              <div className="text-xs text-gray-500">Uptime</div>
              <div className="font-medium">{formatUptime(system.uptime_seconds)}</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Cpu className="text-gray-400" size={18} />
            <div>
              <div className="text-xs text-gray-500">Components</div>
              <div className="font-medium">{system.component_count}</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <MessageSquare className="text-gray-400" size={18} />
            <div>
              <div className="text-xs text-gray-500">Messages</div>
              <div className="font-medium">{system.message_count.toLocaleString()}</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <AlertTriangle className="text-gray-400" size={18} />
            <div>
              <div className="text-xs text-gray-500">Errors</div>
              <div className={`font-medium ${system.error_count > 0 ? 'text-red-500' : ''}`}>
                {system.error_count}
              </div>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}
