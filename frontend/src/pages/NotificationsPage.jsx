import React, { useEffect, useState } from 'react';
import { Bell, CheckCheck, Megaphone, Plus, Trash2 } from 'lucide-react';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import Modal from '../components/Modal';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function NotificationsPage() {
  const { user, setUnreadCount } = useAuth();
  const isSuperAdmin = user?.role === 'SUPER_ADMIN';

  const [notifications, setNotifications] = useState([]);
  const [announcements, setAnnouncements] = useState([]);
  const [loading, setLoading] = useState(true);
  const [annModalOpen, setAnnModalOpen] = useState(false);
  const [annForm, setAnnForm] = useState({ title: '', message: '', priority: 'NORMAL' });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [nRes, aRes] = await Promise.all([api.getNotifications(), api.getAnnouncements()]);
      setNotifications(nRes.items || []);
      setUnreadCount(nRes.unread_count || 0);
      setAnnouncements(aRes.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleMarkRead = async (id) => {
    await api.markNotificationRead(id);
    await loadAll();
  };

  const handleMarkAllRead = async () => {
    await api.markAllNotificationsRead();
    await loadAll();
  };

  const handleCreateAnnouncement = async (e) => {
    e.preventDefault();
    await api.createAnnouncement(annForm);
    setAnnForm({ title: '', message: '', priority: 'NORMAL' });
    setAnnModalOpen(false);
    await loadAll();
  };

  const handleDeleteAnnouncement = async (id) => {
    await api.deleteAnnouncement(id);
    await loadAll();
  };

  if (loading) return <LoadingSpinner label="Loading notifications and announcements..." />;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* In-App Notifications */}
      <div className="lg:col-span-2 space-y-4">
        <div className="card-surface p-5 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">In-App Notifications</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Automatically delivered when wing or all-wings events are published.
            </p>
          </div>
          {notifications.some((n) => !n.is_read) && (
            <button
              onClick={handleMarkAllRead}
              className="px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1.5"
            >
              <CheckCheck className="w-4 h-4 text-plum-700" />
              Mark all read
            </button>
          )}
        </div>

        {notifications.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="No notifications"
            description="Event and announcement updates for your wing will appear here."
          />
        ) : (
          <div className="space-y-2.5">
            {notifications.map((n) => (
              <div
                key={n.event_id}
                className={`card-surface p-4 flex items-start justify-between gap-4 ${
                  n.is_read ? 'opacity-80' : 'border-plum-300 bg-plum-50/30'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    {!n.is_read && (
                      <span className="w-2 h-2 rounded-full bg-plum-700 inline-block" />
                    )}
                    <h4 className="text-sm font-semibold text-slate-900">{n.title}</h4>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                      {n.wing_name || 'AVLGI'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 mt-1">{n.message}</p>
                  <p className="text-[11px] text-slate-400 mt-1.5">
                    {n.created_at?.slice(0, 16).replace('T', ' ')}
                  </p>
                </div>
                {!n.is_read && (
                  <button
                    onClick={() => handleMarkRead(n.event_id)}
                    className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-plum-300 text-[11px] font-medium text-slate-700 shrink-0"
                  >
                    Mark read
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Organizational Announcements */}
      <div className="space-y-4">
        <div className="card-surface p-5 flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
            <Megaphone className="w-4 h-4 text-plum-700" />
            Announcements
          </h3>
          {isSuperAdmin && (
            <button
              onClick={() => setAnnModalOpen(true)}
              className="px-3 py-1.5 rounded-xl bg-plum-700 hover:bg-plum-800 text-white text-xs font-medium flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> New
            </button>
          )}
        </div>

        <div className="space-y-3">
          {announcements.map((a) => (
            <div key={a.event_id} className="card-surface p-4">
              <div className="flex items-start justify-between gap-2">
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                    a.priority === 'HIGH'
                      ? 'bg-rose-50 text-rose-700'
                      : 'bg-plum-50 text-plum-700'
                  }`}
                >
                  {a.priority}
                </span>
                {isSuperAdmin && (
                  <button
                    onClick={() => handleDeleteAnnouncement(a.event_id)}
                    className="text-slate-400 hover:text-rose-600"
                    title="Delete announcement"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
              <h4 className="text-sm font-semibold text-slate-900 mt-2">{a.title}</h4>
              <p className="text-xs text-slate-600 mt-1 leading-relaxed">{a.message}</p>
              <p className="text-[11px] text-slate-400 mt-2">By {a.created_by_name}</p>
            </div>
          ))}
        </div>
      </div>

      <Modal
        open={annModalOpen}
        onClose={() => setAnnModalOpen(false)}
        title="Publish Organizational Announcement"
        subtitle="Broadcasts an announcement and sends in-app notifications to all active members."
      >
        <form onSubmit={handleCreateAnnouncement} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Title *</label>
            <input
              type="text"
              required
              value={annForm.title}
              onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Priority</label>
            <select
              value={annForm.priority}
              onChange={(e) => setAnnForm({ ...annForm, priority: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option value="NORMAL">Normal</option>
              <option value="HIGH">High Priority</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Message *</label>
            <textarea
              rows={4}
              required
              value={annForm.message}
              onChange={(e) => setAnnForm({ ...annForm, message: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setAnnModalOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-plum-700 text-white text-xs font-medium"
            >
              Broadcast Announcement
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
