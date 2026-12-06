import React from 'react';
import { Calendar, Clock, Globe, Lock, MapPin, User } from 'lucide-react';
import Modal from './Modal';

export default function EventDetailModal({ event, onClose }) {
  if (!event) return null;
  const isAllWings = event.visibility === 'ALL_WINGS';
  const isCancelled = event.status === 'CANCELLED';

  return (
    <Modal
      open={Boolean(event)}
      onClose={onClose}
      title={event.title}
      subtitle={`Hosted by ${event.wing_name || event.wing_id} Wing`}
    >
      <div className="space-y-4">
        {event.poster_url && (
          <img
            src={event.poster_url}
            alt={event.title}
            className="w-full max-h-64 object-cover rounded-xl border border-slate-200"
          />
        )}
        <div className="flex flex-wrap gap-2">
          <span
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium ${
              isAllWings
                ? 'bg-plum-50 text-plum-700 border border-plum-200'
                : 'bg-sage-50 text-sage-700 border border-sage-100'
            }`}
          >
            {isAllWings ? <Globe className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
            {isAllWings ? 'All-Wings Event' : 'Wing-Only Event'}
          </span>
          <span
            className={`px-2.5 py-1 rounded-full text-xs font-medium ${
              isCancelled
                ? 'bg-rose-50 text-rose-700 border border-rose-200'
                : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
            }`}
          >
            {event.status}
          </span>
        </div>

        <p className="text-sm text-slate-700 leading-relaxed">{event.description}</p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-4 rounded-xl bg-slate-50 border border-slate-100 text-sm">
          <div className="flex items-center gap-2 text-slate-700">
            <Calendar className="w-4 h-4 text-plum-700 shrink-0" />
            <span>{event.event_date}</span>
          </div>
          <div className="flex items-center gap-2 text-slate-700">
            <Clock className="w-4 h-4 text-plum-700 shrink-0" />
            <span>
              {event.start_time} – {event.end_time}
            </span>
          </div>
          <div className="flex items-center gap-2 text-slate-700 sm:col-span-2">
            <MapPin className="w-4 h-4 text-plum-700 shrink-0" />
            <span>{event.venue}</span>
          </div>
          {event.created_by_name && (
            <div className="flex items-center gap-2 text-slate-500 text-xs sm:col-span-2">
              <User className="w-3.5 h-3.5 shrink-0" />
              <span>Published by {event.created_by_name}</span>
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
