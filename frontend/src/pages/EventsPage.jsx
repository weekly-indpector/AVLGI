import React, { useCallback, useEffect, useState } from 'react';
import {
  Ban,
  Calendar,
  CheckCircle2,
  Clock,
  Edit3,
  Globe,
  ImagePlus,
  Lock,
  MapPin,
  Plus,
  Trash2,
  Workflow,
} from 'lucide-react';
import EventDetailModal from '../components/EventDetailModal';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import Modal from '../components/Modal';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

const EMPTY_FORM = {
  title: '',
  description: '',
  event_date: '2026-12-28',
  start_time: '10:00',
  end_time: '12:30',
  venue: '',
  visibility: 'WING_ONLY',
  wing_id: 'WING-01',
  poster_key: '',
  poster_url: '',
};

export default function EventsPage() {
  const { user, refreshUnread } = useAuth();
  const isSuperAdmin = user?.role === 'SUPER_ADMIN';
  const isWingAdmin = user?.role === 'WING_ADMIN';
  const canCreate = isSuperAdmin || isWingAdmin;

  const [events, setEvents] = useState([]);
  const [wings, setWings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [wingFilter, setWingFilter] = useState('');
  const [visFilter, setVisFilter] = useState('');
  const [selectedEvent, setSelectedEvent] = useState(null);

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [uploadingPoster, setUploadingPoster] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [workflowTrace, setWorkflowTrace] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [evRes, wingRes] = await Promise.all([
        api.getEvents({ wing_id: wingFilter, visibility: visFilter }),
        api.getWings(),
      ]);
      setEvents(evRes.items || []);
      setWings(wingRes.items || []);
    } finally {
      setLoading(false);
    }
  }, [wingFilter, visFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const canModifyEvent = (ev) => {
    if (isSuperAdmin) return true;
    return isWingAdmin && ev.wing_id === user?.wing_id;
  };

  const openCreateModal = () => {
    setEditingId(null);
    setError('');
    setForm({
      ...EMPTY_FORM,
      wing_id: isWingAdmin ? user.wing_id : wings[0]?.wing_id || 'WING-01',
    });
    setFormOpen(true);
  };

  const openEditModal = (ev) => {
    setEditingId(ev.event_id);
    setError('');
    setForm({
      title: ev.title,
      description: ev.description,
      event_date: ev.event_date,
      start_time: ev.start_time,
      end_time: ev.end_time,
      venue: ev.venue,
      visibility: ev.visibility,
      wing_id: ev.wing_id,
      poster_key: ev.poster_key || '',
      poster_url: ev.poster_url || '',
    });
    setFormOpen(true);
  };

  const handlePosterFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingPoster(true);
    setError('');
    try {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const res = await api.uploadPosterBase64(file.name, dataUrl);
      setForm((prev) => ({ ...prev, poster_key: res.key, poster_url: res.poster_url }));
    } catch (err) {
      setError(err.message || 'Poster upload failed.');
    } finally {
      setUploadingPoster(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (editingId) {
        await api.updateEvent(editingId, form);
        setFormOpen(false);
      } else {
        const res = await api.createEvent(form);
        setWorkflowTrace({
          execution_id: res.execution_id,
          notifications_sent: res.notifications_sent,
          steps: res.steps || [],
          title: res.event?.title,
        });
        setFormOpen(false);
        await refreshUnread();
      }
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to save event.');
    } finally {
      setSaving(false);
    }
  };

  const handleCancelEvent = async (ev) => {
    await api.cancelEvent(ev.event_id);
    await loadData();
  };

  const handleDeleteEvent = async (ev) => {
    await api.deleteEvent(ev.event_id);
    await loadData();
  };

  return (
    <div className="space-y-5">
      {/* Header & Filters */}
      <div className="card-surface p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={wingFilter}
            onChange={(e) => setWingFilter(e.target.value)}
            className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm bg-white"
          >
            <option value="">All Visible Wings</option>
            {wings.map((w) => (
              <option key={w.wing_id} value={w.wing_id}>
                {w.name}
              </option>
            ))}
          </select>
          <select
            value={visFilter}
            onChange={(e) => setVisFilter(e.target.value)}
            className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm bg-white"
          >
            <option value="">All Visibility Scopes</option>
            <option value="ALL_WINGS">All-Wings Events</option>
            <option value="WING_ONLY">Wing-Only Events</option>
          </select>
        </div>

        {canCreate && (
          <button
            onClick={openCreateModal}
            className="px-4 py-2.5 rounded-xl bg-plum-700 hover:bg-plum-800 text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors"
          >
            <Plus className="w-4 h-4" />
            Publish Event
          </button>
        )}
      </div>

      {/* Step Functions Workflow Execution Banner */}
      {workflowTrace && (
        <div className="card-surface p-4 border-sage-100 bg-sage-50/70">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-2.5">
              <Workflow className="w-5 h-5 text-sage-700 mt-0.5 shrink-0" />
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  Step Functions Publication Succeeded: {workflowTrace.title}
                </p>
                <p className="text-xs text-slate-600 mt-0.5">
                  Execution ID: <code className="font-mono">{workflowTrace.execution_id}</code> •
                  Dispatched <strong>{workflowTrace.notifications_sent}</strong> in-app notifications.
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {workflowTrace.steps.map((s) => (
                    <span
                      key={s.step}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-slate-200 text-[11px] text-slate-700"
                    >
                      <CheckCircle2 className="w-3 h-3 text-sage-600" />
                      {s.step}
                    </span>
                  ))}
                </div>
              </div>
            </div>
            <button
              onClick={() => setWorkflowTrace(null)}
              className="text-xs text-slate-500 hover:text-slate-800"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingSpinner label="Loading events..." />
      ) : events.length === 0 ? (
        <EmptyState
          icon={Calendar}
          title="No events match your filters"
          description="Try clearing the filters or publish a new community event."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {events.map((ev) => {
            const isAllWings = ev.visibility === 'ALL_WINGS';
            const isCancelled = ev.status === 'CANCELLED';
            return (
              <div
                key={ev.event_id}
                className="card-surface overflow-hidden flex flex-col justify-between"
              >
                <div>
                  {ev.poster_url ? (
                    <img
                      src={ev.poster_url}
                      alt={ev.title}
                      onClick={() => setSelectedEvent(ev)}
                      className="w-full h-40 object-cover cursor-pointer border-b border-slate-100"
                    />
                  ) : (
                    <div
                      onClick={() => setSelectedEvent(ev)}
                      className="h-24 bg-gradient-to-r from-plum-800 to-plum-600 p-4 flex items-end justify-between cursor-pointer text-white"
                    >
                      <span className="text-xs font-medium bg-white/15 px-2.5 py-0.5 rounded-full">
                        {ev.wing_name}
                      </span>
                      <span className="text-xs opacity-90">{ev.event_date}</span>
                    </div>
                  )}

                  <div className="p-5">
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${
                          isAllWings
                            ? 'bg-plum-50 text-plum-700 border border-plum-100'
                            : 'bg-sage-50 text-sage-700 border border-sage-100'
                        }`}
                      >
                        {isAllWings ? (
                          <Globe className="w-3 h-3" />
                        ) : (
                          <Lock className="w-3 h-3" />
                        )}
                        {isAllWings ? 'All Wings' : `${ev.wing_name} Only`}
                      </span>
                      {isCancelled && (
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-700">
                          CANCELLED
                        </span>
                      )}
                    </div>

                    <h3
                      onClick={() => setSelectedEvent(ev)}
                      className="text-base font-semibold text-slate-900 hover:text-plum-700 cursor-pointer"
                    >
                      {ev.title}
                    </h3>
                    <p className="text-xs text-slate-600 mt-1.5 line-clamp-2">{ev.description}</p>

                    <div className="mt-3 space-y-1 text-xs text-slate-500">
                      <div className="flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-plum-600 shrink-0" />
                        <span>
                          {ev.event_date} • {ev.start_time} – {ev.end_time}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <MapPin className="w-3.5 h-3.5 text-plum-600 shrink-0" />
                        <span className="truncate">{ev.venue}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="px-5 py-3 bg-slate-50/70 border-t border-slate-100 flex items-center justify-between gap-2">
                  <button
                    onClick={() => setSelectedEvent(ev)}
                    className="text-xs font-medium text-plum-700 hover:underline"
                  >
                    View Details
                  </button>
                  {canModifyEvent(ev) && (
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => openEditModal(ev)}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-plum-700 hover:bg-white"
                        title="Edit event"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      {!isCancelled && (
                        <button
                          onClick={() => handleCancelEvent(ev)}
                          className="p-1.5 rounded-lg text-slate-500 hover:text-amber-700 hover:bg-white"
                          title="Cancel event"
                        >
                          <Ban className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        onClick={() => handleDeleteEvent(ev)}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-rose-700 hover:bg-white"
                        title="Delete event"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create / Edit Event Modal */}
      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingId ? 'Edit Event' : 'Publish New Event'}
        subtitle={
          editingId
            ? 'Update event schedule, venue, or visibility.'
            : 'Triggers the 6-step AVLGI Event Publication Workflow & notifications.'
        }
      >
        <form onSubmit={handleSubmit} className="space-y-3.5">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs">
              {error}
            </div>
          )}
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Event Title *</label>
            <input
              type="text"
              required
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. Women's Skill Development Workshop"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description *</label>
            <textarea
              rows={3}
              required
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Provide agenda, speakers, and participation details..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Date *</label>
              <input
                type="date"
                required
                value={form.event_date}
                onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Start Time *</label>
              <input
                type="time"
                required
                value={form.start_time}
                onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">End Time *</label>
              <input
                type="time"
                required
                value={form.end_time}
                onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Venue *</label>
            <input
              type="text"
              required
              value={form.venue}
              onChange={(e) => setForm({ ...form, venue: e.target.value })}
              placeholder="e.g. 4th Block Community Hall, Jayanagar"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Host Wing *</label>
              <select
                disabled={isWingAdmin}
                value={form.wing_id}
                onChange={(e) => setForm({ ...form, wing_id: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white disabled:bg-slate-100"
              >
                {wings.map((w) => (
                  <option key={w.wing_id} value={w.wing_id}>
                    {w.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Visibility *</label>
              <select
                value={form.visibility}
                onChange={(e) => setForm({ ...form, visibility: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
              >
                <option value="WING_ONLY">Wing-only event</option>
                <option value="ALL_WINGS">All-wings event</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Event Poster (Optional — stored via S3 / local storage)
            </label>
            <div className="flex items-center gap-3">
              <label className="cursor-pointer px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 inline-flex items-center gap-1.5">
                <ImagePlus className="w-4 h-4 text-plum-700" />
                {uploadingPoster ? 'Uploading...' : 'Upload Poster Image'}
                <input
                  type="file"
                  accept="image/*"
                  onChange={handlePosterFile}
                  className="hidden"
                />
              </label>
              {form.poster_url && (
                <span className="text-xs text-sage-700 font-medium">Poster attached ✓</span>
              )}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || uploadingPoster}
              className="px-4 py-2 rounded-xl bg-plum-700 hover:bg-plum-800 text-white text-xs font-medium disabled:opacity-60"
            >
              {saving ? 'Publishing...' : editingId ? 'Save Changes' : 'Publish Event'}
            </button>
          </div>
        </form>
      </Modal>

      <EventDetailModal event={selectedEvent} onClose={() => setSelectedEvent(null)} />
    </div>
  );
}
