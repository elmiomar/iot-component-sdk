import { useEffect, useState } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { api } from '../utils/api';
import type { SensorReading } from '../types/api';
import { Card } from './Card';

interface SensorChartProps {
  sensorId: string;
  title: string;
  color?: string;
  unit?: string;
  minY?: number;
  maxY?: number;
}

interface ChartDataPoint {
  time: string;
  value: number;
  timestamp: number;
}

export function SensorChart({
  sensorId,
  title,
  color = '#3b82f6',
  unit = '',
  minY,
  maxY,
}: SensorChartProps) {
  const [data, setData] = useState<ChartDataPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [currentValue, setCurrentValue] = useState<number | null>(null);

  // Format timestamp for display
  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  // Convert readings to chart data
  const convertToChartData = (readings: SensorReading[]): ChartDataPoint[] => {
    return readings.map((r) => ({
      time: formatTime(r.timestamp),
      value: r.value,
      timestamp: new Date(r.timestamp).getTime(),
    }));
  };

  // Fetch initial history
  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const response = await api.getSensorHistory(sensorId, 50);
        const chartData = convertToChartData(response.readings);
        setData(chartData);
        if (chartData.length > 0) {
          setCurrentValue(chartData[0].value);
        }
      } catch (e) {
        console.error('Failed to fetch sensor history:', e);
      } finally {
        setLoading(false);
      }
    };

    fetchHistory();
  }, [sensorId]);

  // Poll for new readings
  useEffect(() => {
    const interval = setInterval(async () => {
      try {
        const response = await api.getSensorHistory(sensorId, 1);
        if (response.readings.length > 0) {
          const newReading = response.readings[0];
          const newPoint: ChartDataPoint = {
            time: formatTime(newReading.timestamp),
            value: newReading.value,
            timestamp: new Date(newReading.timestamp).getTime(),
          };

          setData((prev) => {
            // Check if this is a new reading
            if (prev.length === 0 || newPoint.timestamp > prev[0].timestamp) {
              setCurrentValue(newPoint.value);
              // Keep last 50 points
              return [newPoint, ...prev.slice(0, 49)];
            }
            return prev;
          });
        }
      } catch (e) {
        // Ignore polling errors
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [sensorId]);

  // Reverse data for chart (oldest to newest)
  const chartData = [...data].reverse();

  if (loading) {
    return (
      <Card title={title}>
        <div className="h-48 flex items-center justify-center">
          <div className="animate-spin h-8 w-8 border-2 border-blue-500 rounded-full border-t-transparent"></div>
        </div>
      </Card>
    );
  }

  return (
    <Card
      title={title}
      action={
        currentValue !== null && (
          <span className="text-2xl font-bold" style={{ color }}>
            {currentValue.toFixed(1)}
            <span className="text-sm text-gray-500 ml-1">{unit}</span>
          </span>
        )
      }
    >
      <div className="h-48">
        {chartData.length === 0 ? (
          <div className="h-full flex items-center justify-center text-gray-400">
            No data available
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis
                dataKey="time"
                tick={{ fontSize: 10 }}
                stroke="#9ca3af"
                tickLine={false}
              />
              <YAxis
                domain={[minY ?? 'auto', maxY ?? 'auto']}
                tick={{ fontSize: 10 }}
                stroke="#9ca3af"
                tickLine={false}
                width={40}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'white',
                  border: '1px solid #e5e7eb',
                  borderRadius: '8px',
                  fontSize: '12px',
                }}
                formatter={(value) => [`${Number(value).toFixed(2)} ${unit}`, 'Value']}
              />
              <Line
                type="monotone"
                dataKey="value"
                stroke={color}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </Card>
  );
}
