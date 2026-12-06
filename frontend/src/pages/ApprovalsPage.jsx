import React, { useEffect, useState } from 'react';
import { CheckCircle2, UserCheck, XCircle } from 'lucide-react';
import Avatar from '../components/Avatar';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function ApprovalsPage() {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');

  const loadPending = async () => {
    setLoading(true);
    try {
      const res = await api.getPendingMembers();
      setItems(res.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPending();
  }, []);

  const handleDecision = async (userId, approve) => {
    setMessage('');
    try {
      const res = approve ? await api.approveMember(userId) : await api.rejectMember(userId);
      setMessage(res.message);
      await loadPending();
    } catch (err) {
      setMessage(err.message);
    }
  };

  if (loading) return <LoadingSpinner label="Loading pending registrations..." />;

  return (
    <div className="space-y-4">
      <div className="card-surface p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Member Approval Queue</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {user?.role === 'SUPER_ADMIN'
              ? 'Review verified registrations across all 14 Bengaluru wings.'
              : `Review verified registrations assigned to ${user?.wing_name} Wing only.`}
          </p>
        </div>
        <span className="px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-xs font-semibold">
          {items.length} Pending
        </span>
      </div>

      {message && (
        <div className="p-3 rounded-xl bg-sage-50 border border-sage-100 text-sage-700 text-sm">
          {message}
        </div>
      )}

      {items.length === 0 ? (
        <EmptyState
          icon={UserCheck}
          title="All caught up!"
          description="There are no pending member registrations requiring your review right now."
        />
      ) : (
        <div className="space-y-3">
          {items.map((m) => (
            <div
              key={m.user_id}
              className="card-surface p-5 flex flex-col md:flex-row md:items-center justify-between gap-4"
            >
              <div className="flex items-start gap-3.5">
                <Avatar name={m.full_name} initials={m.initials} color={m.avatar_color} size="md" />
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="text-sm font-semibold text-slate-900">{m.full_name}</h3>
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                      {m.member_id}
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-plum-50 text-plum-700 font-medium">
                      {m.wing_name}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 mt-1">
                    {m.occupation} • {m.email} • {m.phone}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Social: {m.instagram_id || m.facebook_id}{' '}
                    {m.linkedin_id ? `• LinkedIn: ${m.linkedin_id}` : ''}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={() => handleDecision(m.user_id, true)}
                  className="px-3.5 py-2 rounded-xl bg-sage-600 hover:bg-sage-700 text-white text-xs font-medium flex items-center gap-1.5"
                >
                  <CheckCircle2 className="w-4 h-4" /> Approve
                </button>
                <button
                  onClick={() => handleDecision(m.user_id, false)}
                  className="px-3.5 py-2 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-medium flex items-center gap-1.5"
                >
                  <XCircle className="w-4 h-4" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
