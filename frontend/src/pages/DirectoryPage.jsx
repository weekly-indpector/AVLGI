import React, { useCallback, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Lock,
  Phone,
  Search,
  Shield,
  Users,
  Briefcase,
  Power,
} from 'lucide-react';
import Avatar from '../components/Avatar';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import Modal from '../components/Modal';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function DirectoryPage() {
  const { user: currentUser } = useAuth();
  const [members, setMembers] = useState([]);
  const [wings, setWings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [wingFilter, setWingFilter] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [page, setPage] = useState(1);
  const [meta, setMeta] = useState({ total: 0, total_pages: 1, page_size: 12 });
  const [selectedMember, setSelectedMember] = useState(null);
  const [feedback, setFeedback] = useState('');

  useEffect(() => {
    api.getWings().then((r) => setWings(r.items || [])).catch(() => {});
  }, []);

  const fetchMembers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getMembers({
        q: query,
        wing_id: wingFilter,
        role: roleFilter,
        page,
        page_size: 12,
      });
      setMembers(res.items || []);
      setMeta({
        total: res.total || 0,
        total_pages: res.total_pages || 1,
        page_size: res.page_size || 12,
      });
    } finally {
      setLoading(false);
    }
  }, [query, wingFilter, roleFilter, page]);

  useEffect(() => {
    const timer = setTimeout(fetchMembers, 180);
    return () => clearTimeout(timer);
  }, [fetchMembers]);

  const canManageMember = (target) => {
    if (!currentUser || !target) return false;
    if (target.role === 'SUPER_ADMIN') return false;
    if (currentUser.role === 'SUPER_ADMIN') return true;
    return (
      currentUser.role === 'WING_ADMIN' &&
      currentUser.wing_id === target.wing_id &&
      target.role === 'MEMBER'
    );
  };

  const handleToggleStatus = async (target) => {
    const nextStatus = target.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE';
    try {
      const res = await api.updateMemberStatus(target.user_id, nextStatus);
      setFeedback(res.message);
      setSelectedMember(res.user);
      await fetchMembers();
    } catch (err) {
      setFeedback(err.message);
    }
  };

  return (
    <div className="space-y-5">
      {/* Search & Filter Toolbar */}
      <div className="card-surface p-4 sm:p-5 space-y-3">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Search by full name, occupation, Member ID (AVLGI-M-...), or phone number..."
              className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-plum-600/20 focus:border-plum-600"
            />
          </div>
          <select
            value={wingFilter}
            onChange={(e) => {
              setWingFilter(e.target.value);
              setPage(1);
            }}
            className="px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm bg-white md:w-52"
          >
            <option value="">All 14 Bengaluru Wings</option>
            {wings.map((w) => (
              <option key={w.wing_id} value={w.wing_id}>
                {w.name}
              </option>
            ))}
          </select>
          <select
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
            className="px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm bg-white md:w-44"
          >
            <option value="">All Roles</option>
            <option value="MEMBER">Members Only</option>
            <option value="WING_ADMIN">Wing Admins</option>
            <option value="SUPER_ADMIN">Super Admin</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            Showing <strong>{members.length}</strong> of <strong>{meta.total}</strong> profiles
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-500">
            <Lock className="w-3.5 h-3.5 text-plum-600" />
            Privacy control: Personal phone &amp; email are masked outside your administrative scope.
          </span>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-xl bg-sage-50 border border-sage-100 text-sage-700 text-sm">
          {feedback}
        </div>
      )}

      {loading ? (
        <LoadingSpinner label="Loading member directory..." />
      ) : members.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No matching members found"
          description="Try clearing your search query or selecting a different Bengaluru wing."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {members.map((m) => (
              <div
                key={m.user_id}
                onClick={() => setSelectedMember(m)}
                className="card-surface p-5 hover:border-plum-300 transition-all cursor-pointer flex flex-col justify-between gap-4"
              >
                <div className="flex items-start gap-3.5">
                  <Avatar
                    name={m.full_name}
                    initials={m.initials}
                    color={m.avatar_color}
                    size="md"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-slate-900 truncate">
                        {m.full_name}
                      </h3>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600 shrink-0">
                        {m.member_id}
                      </span>
                    </div>
                    <p className="text-xs text-plum-700 font-medium mt-0.5">
                      {m.wing_name || 'Central HQ'}
                      {m.role !== 'MEMBER' && (
                        <span className="ml-1.5 px-1.5 py-0.5 rounded bg-plum-50 border border-plum-100 text-[10px]">
                          {m.role === 'SUPER_ADMIN' ? 'Super Admin' : 'Wing Admin'}
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5 truncate">
                      <Briefcase className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                      {m.occupation}
                    </p>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-100 space-y-1.5 text-xs text-slate-600">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Phone className="w-3.5 h-3.5 text-slate-400" />
                      {m.phone}
                    </span>
                    {m.phone_masked && (
                      <span className="text-[10px] text-slate-400 flex items-center gap-0.5">
                        <Shield className="w-3 h-3" /> Masked
                      </span>
                    )}
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-slate-500 truncate">
                    <span className="truncate">
                      {m.instagram_id || m.facebook_id || m.linkedin_id || '—'}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                        m.status === 'ACTIVE'
                          ? 'bg-emerald-50 text-emerald-700'
                          : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {m.status}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between card-surface px-5 py-3">
            <p className="text-xs text-slate-500">
              Page <strong>{page}</strong> of <strong>{meta.total_pages}</strong>
            </p>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 flex items-center gap-1"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Previous
              </button>
              <button
                disabled={page >= meta.total_pages}
                onClick={() => setPage((p) => Math.min(meta.total_pages, p + 1))}
                className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 flex items-center gap-1"
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </>
      )}

      {/* Member Detail Modal */}
      <Modal
        open={Boolean(selectedMember)}
        onClose={() => setSelectedMember(null)}
        title={selectedMember?.full_name || ''}
        subtitle={`${selectedMember?.member_id || ''} • ${selectedMember?.wing_name || ''}`}
      >
        {selectedMember && (
          <div className="space-y-4">
            <div className="flex items-center gap-4">
              <Avatar
                name={selectedMember.full_name}
                initials={selectedMember.initials}
                color={selectedMember.avatar_color}
                size="lg"
              />
              <div>
                <p className="text-sm font-semibold text-slate-900">{selectedMember.occupation}</p>
                <p className="text-xs text-slate-500 mt-0.5">{selectedMember.bio}</p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-4 rounded-xl bg-slate-50 border border-slate-100 text-xs">
              <div>
                <span className="text-slate-400 block">Phone</span>
                <span className="font-medium text-slate-800">{selectedMember.phone}</span>
              </div>
              <div>
                <span className="text-slate-400 block">Email</span>
                <span className="font-medium text-slate-800">{selectedMember.email}</span>
              </div>
              <div>
                <span className="text-slate-400 block">Instagram</span>
                <span className="font-medium text-slate-800">{selectedMember.instagram_id || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block">Facebook</span>
                <span className="font-medium text-slate-800">{selectedMember.facebook_id || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block">LinkedIn</span>
                <span className="font-medium text-slate-800">{selectedMember.linkedin_id || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block">Account Status</span>
                <span className="font-medium text-slate-800">{selectedMember.status}</span>
              </div>
            </div>

            {canManageMember(selectedMember) && (
              <div className="flex justify-end pt-2 border-t border-slate-100">
                <button
                  onClick={() => handleToggleStatus(selectedMember)}
                  className={`px-4 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 ${
                    selectedMember.status === 'ACTIVE'
                      ? 'bg-rose-50 text-rose-700 hover:bg-rose-100 border border-rose-200'
                      : 'bg-sage-50 text-sage-700 hover:bg-sage-100 border border-sage-100'
                  }`}
                >
                  <Power className="w-3.5 h-3.5" />
                  {selectedMember.status === 'ACTIVE' ? 'Deactivate Account' : 'Activate Account'}
                </button>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
