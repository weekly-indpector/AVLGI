import React, { useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  Building2,
  Calendar,
  CalendarPlus,
  Clock,
  Megaphone,
  UserCheck,
  Users,
  ArrowRight,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import Avatar from '../components/Avatar';
import EventDetailModal from '../components/EventDetailModal';
import { LoadingSpinner } from '../components/EmptyState';
import StatCard from '../components/StatCard';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function DashboardPage({ onNavigate }) {
  const { user, refreshUnread } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [actionMsg, setActionMsg] = useState('');

  const loadDashboard = async () => {
    setLoading(true);
    try {
      const res = await api.getDashboard();
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const handleQuickApprove = async (memberId, approve) => {
    try {
      const res = approve
        ? await api.approveMember(memberId)
        : await api.rejectMember(memberId);
      setActionMsg(res.message);
      await loadDashboard();
      await refreshUnread();
    } catch (err) {
      setActionMsg(err.message);
    }
  };

  if (loading) return <LoadingSpinner label="Loading dashboard..." />;
  if (!data) return null;

  const stats = data.stats || {};

  // SUPER ADMIN DASHBOARD
  if (data.role === 'SUPER_ADMIN') {
    const maxWingCount = Math.max(
      1,
      ...(data.wing_distribution || []).map((w) => w.active_members || 0)
    );

    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label="Total Active Members"
            value={stats.total_members}
            hint="Across 14 Bengaluru wings"
            icon={Users}
            accent="plum"
          />
          <StatCard
            label="Bengaluru Wings"
            value={stats.total_wings}
            hint={`${stats.total_wing_admins} Wing Admins reporting`}
            icon={Building2}
            accent="sage"
          />
          <StatCard
            label="Total Events"
            value={stats.total_events}
            hint={`${stats.upcoming_events_count} upcoming`}
            icon={Calendar}
            accent="indigo"
          />
          <StatCard
            label="Pending Registrations"
            value={stats.pending_registrations}
            hint="Awaiting Wing/Super Admin review"
            icon={UserCheck}
            accent="amber"
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Wing-wise Member Distribution */}
          <div className="lg:col-span-2 card-surface p-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Wing-wise Member Distribution
                </h2>
                <p className="text-xs text-slate-500">
                  Active &amp; pending members across all 14 Bengaluru wings
                </p>
              </div>
              <button
                onClick={() => onNavigate('wings')}
                className="text-xs font-medium text-plum-700 hover:underline flex items-center gap-1"
              >
                Manage Wings <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
            <div className="space-y-2.5">
              {(data.wing_distribution || []).map((w) => {
                const pct = Math.round(((w.active_members || 0) / maxWingCount) * 100);
                return (
                  <div key={w.wing_id} className="flex items-center gap-3 text-xs">
                    <div className="w-32 shrink-0 font-medium text-slate-700 truncate">{w.name}</div>
                    <div className="flex-1 h-2.5 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-plum-600 rounded-full transition-all"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="w-20 text-right text-slate-600 tabular-nums">
                      {w.active_members} active
                      {w.pending_members > 0 ? ` (+${w.pending_members})` : ''}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Upcoming Events & Announcements */}
          <div className="space-y-6">
            <div className="card-surface p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-slate-900">Upcoming Events</h3>
                <button
                  onClick={() => onNavigate('events')}
                  className="text-xs font-medium text-plum-700 hover:underline"
                >
                  View all
                </button>
              </div>
              <div className="space-y-2.5">
                {(data.upcoming_events || []).slice(0, 4).map((ev) => (
                  <button
                    key={ev.event_id}
                    onClick={() => setSelectedEvent(ev)}
                    className="w-full text-left p-3 rounded-xl border border-slate-100 hover:border-plum-200 hover:bg-plum-50/40 transition-colors"
                  >
                    <p className="text-sm font-medium text-slate-900 truncate">{ev.title}</p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {ev.event_date} • {ev.wing_name}
                    </p>
                  </button>
                ))}
              </div>
            </div>

            <div className="card-surface p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                  <Activity className="w-4 h-4 text-plum-700" />
                  Recent Activities
                </h3>
              </div>
              <div className="space-y-2.5 max-h-56 overflow-y-auto">
                {(data.recent_activities || []).slice(0, 6).map((act, idx) => (
                  <div key={idx} className="text-xs border-l-2 border-plum-200 pl-3 py-0.5">
                    <p className="text-slate-700">{act.message}</p>
                    <p className="text-[11px] text-slate-400">
                      {act.action} • {act.timestamp?.slice(0, 16).replace('T', ' ')}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>

        <EventDetailModal event={selectedEvent} onClose={() => setSelectedEvent(null)} />
      </div>
    );
  }

  // WING ADMIN DASHBOARD
  if (data.role === 'WING_ADMIN') {
    return (
      <div className="space-y-6">
        <div className="card-surface p-6 bg-gradient-to-r from-plum-800 to-plum-700 text-white border-0 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-plum-200 font-semibold">
              Wing Administrator • {data.wing?.name}
            </p>
            <h2 className="text-xl sm:text-2xl font-bold mt-1">
              Welcome, {user?.full_name}
            </h2>
            <p className="text-xs sm:text-sm text-plum-100 mt-1">
              {data.wing?.meeting_location} • Reporting to Super Admin
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onNavigate('events')}
              className="px-4 py-2 rounded-xl bg-white text-plum-800 font-medium text-xs sm:text-sm flex items-center gap-1.5 hover:bg-plum-50"
            >
              <CalendarPlus className="w-4 h-4" />
              Create Wing Event
            </button>
            <button
              onClick={() => onNavigate('approvals')}
              className="px-4 py-2 rounded-xl bg-white/15 text-white border border-white/25 font-medium text-xs sm:text-sm hover:bg-white/25"
            >
              Review Approvals ({stats.pending_approvals || 0})
            </button>
          </div>
        </div>

        {actionMsg && (
          <div className="p-3 rounded-xl bg-sage-50 border border-sage-100 text-sage-700 text-sm">
            {actionMsg}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label={`${data.wing?.name || 'Wing'} Active Members`}
            value={stats.wing_member_count}
            icon={Users}
            accent="plum"
          />
          <StatCard
            label="Pending Approvals"
            value={stats.pending_approvals}
            hint="In your wing"
            icon={UserCheck}
            accent="amber"
          />
          <StatCard
            label="Upcoming Wing Events"
            value={stats.upcoming_wing_events}
            icon={Calendar}
            accent="sage"
          />
          <StatCard
            label="Unread Notifications"
            value={stats.unread_notifications}
            icon={Bell}
            accent="indigo"
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Pending Member Approvals */}
          <div className="card-surface p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-slate-900">
                Pending Approvals ({data.wing?.name})
              </h3>
              <button
                onClick={() => onNavigate('approvals')}
                className="text-xs font-medium text-plum-700 hover:underline"
              >
                Open queue
              </button>
            </div>
            {(data.pending_members || []).length === 0 ? (
              <p className="text-sm text-slate-500 py-6 text-center">
                No pending member approvals for {data.wing?.name}.
              </p>
            ) : (
              <div className="space-y-3">
                {data.pending_members.map((m) => (
                  <div
                    key={m.user_id}
                    className="p-3.5 rounded-xl border border-slate-100 flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <Avatar name={m.full_name} initials={m.initials} color={m.avatar_color} />
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-slate-900 truncate">{m.full_name}</p>
                        <p className="text-xs text-slate-500 truncate">
                          {m.occupation} • {m.phone}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        onClick={() => handleQuickApprove(m.user_id, true)}
                        className="p-1.5 rounded-lg bg-sage-50 text-sage-700 hover:bg-sage-100"
                        title="Approve"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleQuickApprove(m.user_id, false)}
                        className="p-1.5 rounded-lg bg-rose-50 text-rose-700 hover:bg-rose-100"
                        title="Reject"
                      >
                        <XCircle className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Upcoming Events & Recent Registrations */}
          <div className="card-surface p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-slate-900">Upcoming Events</h3>
              <button
                onClick={() => onNavigate('calendar')}
                className="text-xs font-medium text-plum-700 hover:underline"
              >
                Open Calendar
              </button>
            </div>
            <div className="space-y-2.5">
              {(data.upcoming_events || []).slice(0, 5).map((ev) => (
                <button
                  key={ev.event_id}
                  onClick={() => setSelectedEvent(ev)}
                  className="w-full text-left p-3 rounded-xl border border-slate-100 hover:border-plum-200 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">{ev.title}</p>
                    <p className="text-xs text-slate-500">
                      {ev.event_date} ({ev.start_time}) • {ev.wing_name}
                    </p>
                  </div>
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-plum-50 text-plum-700 shrink-0">
                    {ev.visibility === 'ALL_WINGS' ? 'All Wings' : 'Wing Only'}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <EventDetailModal event={selectedEvent} onClose={() => setSelectedEvent(null)} />
      </div>
    );
  }

  // MEMBER DASHBOARD
  return (
    <div className="space-y-6">
      <div className="card-surface p-6 bg-gradient-to-r from-plum-800 to-plum-700 text-white border-0 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <Avatar
            name={user?.full_name}
            initials={user?.initials}
            color={user?.avatar_color}
            size="lg"
          />
          <div>
            <p className="text-xs uppercase tracking-wider text-plum-200 font-semibold">
              {user?.wing_name} Wing • {user?.member_id}
            </p>
            <h2 className="text-xl sm:text-2xl font-bold mt-0.5">
              Welcome back, {user?.full_name}
            </h2>
            <p className="text-xs sm:text-sm text-plum-100 mt-0.5">{user?.occupation}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => onNavigate('directory')}
            className="px-4 py-2 rounded-xl bg-white text-plum-800 font-medium text-xs sm:text-sm hover:bg-plum-50"
          >
            Member Directory
          </button>
          <button
            onClick={() => onNavigate('calendar')}
            className="px-4 py-2 rounded-xl bg-white/15 border border-white/25 text-white font-medium text-xs sm:text-sm hover:bg-white/25"
          >
            Event Calendar
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Community Members" value={stats.total_members} icon={Users} accent="plum" />
        <StatCard label="Bengaluru Wings" value={stats.total_wings} icon={Building2} accent="sage" />
        <StatCard label="Upcoming Events" value={stats.upcoming_events_count} icon={Calendar} accent="indigo" />
        <StatCard label="Unread Notifications" value={stats.unread_notifications} icon={Bell} accent="amber" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card-surface p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-base font-semibold text-slate-900">Upcoming Events</h3>
            <button
              onClick={() => onNavigate('calendar')}
              className="text-xs font-medium text-plum-700 hover:underline"
            >
              Shared Calendar →
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {(data.upcoming_events || []).map((ev) => (
              <button
                key={ev.event_id}
                onClick={() => setSelectedEvent(ev)}
                className="text-left p-4 rounded-xl border border-slate-100 hover:border-plum-200 hover:bg-plum-50/30 transition-colors"
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-plum-50 text-plum-700">
                    {ev.wing_name}
                  </span>
                  <span className="text-[11px] text-slate-500 flex items-center gap-1">
                    <Clock className="w-3 h-3" /> {ev.event_date}
                  </span>
                </div>
                <p className="text-sm font-semibold text-slate-900 line-clamp-1">{ev.title}</p>
                <p className="text-xs text-slate-500 mt-1 line-clamp-2">{ev.venue}</p>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-6">
          <div className="card-surface p-5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-slate-900">Recent Notifications</h3>
              <button
                onClick={() => onNavigate('notifications')}
                className="text-xs font-medium text-plum-700 hover:underline"
              >
                View all
              </button>
            </div>
            {(data.recent_notifications || []).length === 0 ? (
              <p className="text-xs text-slate-500 py-4 text-center">No notifications yet.</p>
            ) : (
              <div className="space-y-2.5">
                {data.recent_notifications.map((n) => (
                  <div
                    key={n.event_id}
                    className={`p-3 rounded-xl border text-xs ${
                      n.is_read ? 'bg-white border-slate-100' : 'bg-plum-50/50 border-plum-200'
                    }`}
                  >
                    <p className="font-semibold text-slate-900">{n.title}</p>
                    <p className="text-slate-600 mt-0.5 line-clamp-2">{n.message}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card-surface p-5">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5 mb-3">
              <Megaphone className="w-4 h-4 text-plum-700" />
              Announcements
            </h3>
            <div className="space-y-2.5">
              {(data.announcements || []).map((a) => (
                <div key={a.event_id} className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-xs">
                  <p className="font-semibold text-slate-900">{a.title}</p>
                  <p className="text-slate-600 mt-1">{a.message}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      <EventDetailModal event={selectedEvent} onClose={() => setSelectedEvent(null)} />
    </div>
  );
}
