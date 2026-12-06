import React from 'react';

export default function StatCard({ label, value, hint, icon: Icon, accent = 'plum' }) {
  const tones = {
    plum: 'bg-plum-50 text-plum-700 border-plum-100',
    sage: 'bg-sage-50 text-sage-700 border-sage-100',
    amber: 'bg-amber-50 text-amber-700 border-amber-100',
    indigo: 'bg-indigo-50 text-indigo-700 border-indigo-100',
  };

  return (
    <div className="card-surface p-5 flex items-start justify-between gap-4 hover:border-plum-200 transition-colors">
      <div>
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
        <p className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">{value}</p>
        {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      </div>
      {Icon && (
        <div className={`p-2.5 rounded-xl border ${tones[accent] || tones.plum}`}>
          <Icon className="w-5 h-5" />
        </div>
      )}
    </div>
  );
}
