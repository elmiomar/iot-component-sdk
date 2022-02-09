import { useEffect, useState, useCallback } from 'react';
import { ChevronDown, ChevronUp, RefreshCw } from 'lucide-react';
import { api } from '../utils/api';
import type { MessageRecord } from '../types/api';
import { Card } from './Card';

const messageTypeColors: Record<string, string> = {
  'sensor.reading': 'bg-blue-100 text-blue-800',
  'actuator.command': 'bg-purple-100 text-purple-800',
  'actuator.status': 'bg-green-100 text-green-800',
  'alert.triggered': 'bg-red-100 text-red-800',
  'alert.cleared': 'bg-gray-100 text-gray-800',
  'system.heartbeat': 'bg-gray-100 text-gray-600',
};

export function MessageInspector() {
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [topicFilter, setTopicFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [autoRefresh, setAutoRefresh] = useState(true);

  const fetchMessages = useCallback(async () => {
    try {
      const data = await api.getMessages({
        limit: 50,
        topic: topicFilter || undefined,
        type: typeFilter || undefined,
      });
      setMessages(data.messages);
    } catch (e) {
      console.error('Failed to fetch messages:', e);
    } finally {
      setLoading(false);
    }
  }, [topicFilter, typeFilter]);

  useEffect(() => {
    fetchMessages();
  }, [fetchMessages]);

  useEffect(() => {
    if (!autoRefresh) return;

    const interval = setInterval(fetchMessages, 1000);
    return () => clearInterval(interval);
  }, [autoRefresh, fetchMessages]);

  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      fractionalSecondDigits: 2,
    });
  };

  const getTypeColor = (type: string) => {
    for (const [key, color] of Object.entries(messageTypeColors)) {
      if (type.includes(key)) return color;
    }
    return 'bg-gray-100 text-gray-800';
  };

  return (
    <Card
      title="Message Inspector"
      action={
        <div className="flex items-center gap-2">
          <button
            onClick={() => setAutoRefresh(!autoRefresh)}
            className={`p-1.5 rounded ${autoRefresh ? 'bg-green-100 text-green-600' : 'bg-gray-100 text-gray-600'}`}
            title={autoRefresh ? 'Auto-refresh on' : 'Auto-refresh off'}
          >
            <RefreshCw size={16} className={autoRefresh ? 'animate-spin' : ''} />
          </button>
        </div>
      }
    >
      <div className="space-y-3">
        {/* Filters */}
        <div className="flex gap-2">
          <div className="flex-1">
            <input
              type="text"
              placeholder="Filter by topic..."
              value={topicFilter}
              onChange={(e) => setTopicFilter(e.target.value)}
              className="w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div className="flex-1">
            <input
              type="text"
              placeholder="Filter by type..."
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {/* Message list */}
        <div className="max-h-96 overflow-y-auto space-y-1">
          {loading ? (
            <div className="text-center py-4 text-gray-400">Loading...</div>
          ) : messages.length === 0 ? (
            <div className="text-center py-4 text-gray-400">No messages</div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className="border border-gray-100 rounded-lg overflow-hidden"
              >
                <div
                  className="flex items-center gap-2 p-2 bg-gray-50 cursor-pointer hover:bg-gray-100"
                  onClick={() => setExpandedId(expandedId === msg.id ? null : msg.id)}
                >
                  <span className="text-xs text-gray-500 font-mono w-20">
                    {formatTime(msg.timestamp)}
                  </span>
                  <span
                    className={`px-1.5 py-0.5 text-xs font-medium rounded ${getTypeColor(msg.type)}`}
                  >
                    {msg.type.split('.').pop()}
                  </span>
                  <span className="text-xs text-gray-600 truncate flex-1">
                    {msg.topic}
                  </span>
                  <span className="text-xs text-gray-400">{msg.source}</span>
                  {expandedId === msg.id ? (
                    <ChevronUp size={14} className="text-gray-400" />
                  ) : (
                    <ChevronDown size={14} className="text-gray-400" />
                  )}
                </div>

                {expandedId === msg.id && (
                  <div className="p-2 bg-white border-t border-gray-100">
                    <pre className="text-xs text-gray-700 overflow-x-auto whitespace-pre-wrap">
                      {JSON.stringify(msg.payload, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </Card>
  );
}
