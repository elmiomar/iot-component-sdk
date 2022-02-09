interface StatusBadgeProps {
  status: string;
  size?: 'sm' | 'md' | 'lg';
}

const statusColors: Record<string, string> = {
  running: 'bg-green-500',
  ready: 'bg-green-400',
  stopped: 'bg-gray-400',
  error: 'bg-red-500',
  warning: 'bg-yellow-500',
  on: 'bg-green-500',
  off: 'bg-gray-400',
  paused: 'bg-yellow-500',
  initializing: 'bg-blue-400',
};

const sizeClasses = {
  sm: 'px-2 py-0.5 text-xs',
  md: 'px-2.5 py-1 text-sm',
  lg: 'px-3 py-1.5 text-base',
};

export function StatusBadge({ status, size = 'md' }: StatusBadgeProps) {
  const colorClass = statusColors[status.toLowerCase()] || 'bg-gray-400';

  return (
    <span
      className={`inline-flex items-center rounded-full font-medium text-white ${colorClass} ${sizeClasses[size]}`}
    >
      {status}
    </span>
  );
}
