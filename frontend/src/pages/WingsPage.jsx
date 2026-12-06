import React, { useEffect, useState } from 'react';
import { Building2, Edit3, MapPin, ShieldCheck, UserPlus, Users } from 'lucide-react';
import { LoadingSpinner } from '../components/EmptyState';
import Modal from '../components/Modal';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function WingsPage() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === 'SUPER_ADMIN';

  const [wings, setWings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState('');
  const [editingWing, setEditingWing] = useState(null);
  const [adminModalWing, setAdminModalWing] = useState(null);
  const [adminForm, setAdminForm] = useState({
    full_name: '',
    email: '',
    phone: '',
    occupation: 'Wing Coordinator',
    instagram_id: '',
    password: 'AvlgiDemo@2026',
  });

  const loadWings = async () => {
    setLoading(true);
    try {
      const res = await api.getWings();
      setWings(res.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWings();
  }, []);

  const handleSaveWing = async (e) => {
    e.preventDefault();
    try {
      await api.updateWing(editingWing.wing_id, {
        name: editingWing.name,
        area: editingWing.area,
        meeting_location: editingWing.meeting_location,
        description: editingWing.description,
      });
      setFeedback(`Updated ${editingWing.name} Wing details.`);
      setEditingWing(null);
      await loadWings();
    } catch (err) {
      setFeedback(err.message);
    }
  };

  const handleAssignWingAdmin = async (e) => {
    e.preventDefault();
    try {
      const res = await api.createWingAdmin({
        ...adminForm,
        wing_id: adminModalWing.wing_id,
      });
      setFeedback(res.message);
      setAdminModalWing(null);
      setAdminForm({
        full_name: '',
        email: '',
        phone: '',
        occupation: 'Wing Coordinator',
        instagram_id: '',
        password: 'AvlgiDemo@2026',
      });
      await loadWings();
    } catch (err) {
      setFeedback(err.message);
    }
  };

  if (loading) return <LoadingSpinner label="Loading 14 Bengaluru wings..." />;

  return (
    <div className="space-y-5">
      <div className="card-surface p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            14 Bengaluru Community Wings
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Each wing has one designated Wing Admin reporting directly to the Super Admin.
          </p>
        </div>
        <span className="px-3 py-1 rounded-full bg-plum-50 border border-plum-100 text-plum-700 text-xs font-semibold">
          {wings.length} Active Wings
        </span>
      </div>

      {feedback && (
        <div className="p-3 rounded-xl bg-sage-50 border border-sage-100 text-sage-700 text-sm">
          {feedback}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {wings.map((w) => (
          <div key={w.wing_id} className="card-surface p-5 flex flex-col justify-between gap-4">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-xl bg-plum-50 text-plum-700 border border-plum-100">
                    <Building2 className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">{w.name}</h3>
                    <p className="text-xs text-slate-500">{w.area}</p>
                  </div>
                </div>
                <span className="text-[11px] font-mono text-slate-400">{w.wing_id}</span>
              </div>

              <p className="mt-3 text-xs text-slate-600 line-clamp-2">{w.description}</p>
              <p className="mt-2 text-xs text-slate-500 flex items-start gap-1.5">
                <MapPin className="w-3.5 h-3.5 shrink-0 text-slate-400 mt-0.5" />
                <span>{w.meeting_location}</span>
              </p>
            </div>

            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500 flex items-center gap-1">
                  <ShieldCheck className="w-3.5 h-3.5 text-plum-600" />
                  Wing Admin:
                </span>
                <span className="font-medium text-slate-800">{w.wing_admin_name}</span>
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500 flex items-center gap-1">
                  <Users className="w-3.5 h-3.5 text-sage-600" />
                  Members:
                </span>
                <span className="font-semibold text-slate-800">
                  {w.active_member_count} active
                  {w.pending_member_count > 0 ? ` • ${w.pending_member_count} pending` : ''}
                </span>
              </div>

              {isSuperAdmin && (
                <div className="pt-2 flex gap-2">
                  <button
                    onClick={() => setEditingWing({ ...w })}
                    className="flex-1 py-1.5 px-2.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 flex items-center justify-center gap-1"
                  >
                    <Edit3 className="w-3.5 h-3.5" /> Edit Wing
                  </button>
                  <button
                    onClick={() => setAdminModalWing(w)}
                    className="flex-1 py-1.5 px-2.5 rounded-lg bg-plum-50 border border-plum-200 text-xs font-medium text-plum-800 hover:bg-plum-100 flex items-center justify-center gap-1"
                  >
                    <UserPlus className="w-3.5 h-3.5" /> Replace Admin
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Edit Wing Modal */}
      <Modal
        open={Boolean(editingWing)}
        onClose={() => setEditingWing(null)}
        title={`Edit ${editingWing?.name || ''} Wing`}
      >
        {editingWing && (
          <form onSubmit={handleSaveWing} className="space-y-3.5">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Wing Name</label>
              <input
                type="text"
                required
                value={editingWing.name}
                onChange={(e) => setEditingWing({ ...editingWing, name: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Zone / Area</label>
              <input
                type="text"
                required
                value={editingWing.area}
                onChange={(e) => setEditingWing({ ...editingWing, area: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Meeting Location</label>
              <input
                type="text"
                required
                value={editingWing.meeting_location}
                onChange={(e) =>
                  setEditingWing({ ...editingWing, meeting_location: e.target.value })
                }
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
              <textarea
                rows={3}
                value={editingWing.description}
                onChange={(e) => setEditingWing({ ...editingWing, description: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingWing(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-xl bg-plum-700 text-white text-xs font-medium"
              >
                Save Changes
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Create/Replace Wing Admin Modal */}
      <Modal
        open={Boolean(adminModalWing)}
        onClose={() => setAdminModalWing(null)}
        title={`Assign Wing Admin — ${adminModalWing?.name || ''}`}
        subtitle="Deactivates the previous Wing Admin and assigns a new one reporting to Super Admin."
      >
        <form onSubmit={handleAssignWingAdmin} className="space-y-3.5">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Full Name *</label>
            <input
              type="text"
              required
              value={adminForm.full_name}
              onChange={(e) => setAdminForm({ ...adminForm, full_name: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email *</label>
              <input
                type="email"
                required
                value={adminForm.email}
                onChange={(e) => setAdminForm({ ...adminForm, email: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Phone *</label>
              <input
                type="tel"
                required
                value={adminForm.phone}
                onChange={(e) => setAdminForm({ ...adminForm, phone: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Instagram ID</label>
              <input
                type="text"
                value={adminForm.instagram_id}
                onChange={(e) => setAdminForm({ ...adminForm, instagram_id: e.target.value })}
                placeholder="@wingadmin.avlgi"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Initial Password *</label>
              <input
                type="password"
                required
                minLength={8}
                value={adminForm.password}
                onChange={(e) => setAdminForm({ ...adminForm, password: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setAdminModalWing(null)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-plum-700 text-white text-xs font-medium"
            >
              Assign Wing Admin
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
