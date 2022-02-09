import { useEffect, useState } from 'react';
import { Thermometer, Droplets, Power, Settings, ChevronRight } from 'lucide-react';
import { api } from '../utils/api';
import type { ComponentInfo } from '../types/api';
import { Card } from './Card';
import { StatusBadge } from './StatusBadge';

const componentIcons: Record<string, typeof Thermometer> = {
  'sensor.temperature': Thermometer,
  'sensor.humidity': Droplets,
  'sensor.soil_moisture': Droplets,
  'actuator.pump': Power,
  'actuator.relay': Power,
  'controller.hysteresis': Settings,
  'processor.threshold': Settings,
};

interface ComponentListProps {
  onSelectComponent?: (component: ComponentInfo) => void;
}

export function ComponentList({ onSelectComponent }: ComponentListProps) {
  const [components, setComponents] = useState<ComponentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchComponents = async () => {
      try {
        const data = await api.getComponents();
        setComponents(data.components);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to fetch components');
      } finally {
        setLoading(false);
      }
    };

    fetchComponents();
    const interval = setInterval(fetchComponents, 3000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <Card title="Components">
        <div className="animate-pulse space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-12 bg-gray-200 rounded"></div>
          ))}
        </div>
      </Card>
    );
  }

  if (error) {
    return (
      <Card title="Components">
        <div className="text-red-500">{error}</div>
      </Card>
    );
  }

  return (
    <Card title="Components" action={<span className="text-sm text-gray-500">{components.length} total</span>}>
      <div className="space-y-2">
        {components.length === 0 ? (
          <p className="text-gray-500 text-center py-4">No components registered</p>
        ) : (
          components.map((component) => {
            const Icon = componentIcons[component.component_type] || Settings;
            return (
              <div
                key={component.id}
                className="flex items-center justify-between p-3 bg-gray-50 rounded-lg hover:bg-gray-100 cursor-pointer transition-colors"
                onClick={() => onSelectComponent?.(component)}
              >
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-white rounded-lg shadow-sm">
                    <Icon size={20} className="text-blue-600" />
                  </div>
                  <div>
                    <div className="font-medium text-gray-800">{component.name}</div>
                    <div className="text-xs text-gray-500">{component.component_type}</div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={component.state} size="sm" />
                  <ChevronRight size={18} className="text-gray-400" />
                </div>
              </div>
            );
          })
        )}
      </div>
    </Card>
  );
}
