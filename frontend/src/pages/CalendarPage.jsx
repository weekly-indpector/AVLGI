import React, { useEffect, useMemo, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight, Clock, MapPin } from 'lucide-react';
import EventDetailModal from '../components/EventDetailModal';
import { LoadingSpinner } from '../components/EmptyState';
import { api } from '../services/api';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

export default function CalendarPage() {
  const [cursor, setCursor] = useState({ year: 2026, month: 11 }); // 0-indexed: 11 = Dec 2026
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState('2026-12-08');
  const [selectedEvent, setSelectedEvent] = useState(null);

  useEffect(() => {
    setLoading(true);
    api
      .getEvents()
      .then((res) => setEvents(res.items || []))
      .finally(() => setLoading(false));
  }, []);

  const eventsByDate = useMemo(() => {
    const map = {};
    for (const ev of events) {
      const d = ev.event_date;
      if (!map[d]) map[d] = [];
      map[d].push(ev);
    }
    return map;
  }, [events]);

  const calendarCells = useMemo(() => {
    const firstDay = new Date(cursor.year, cursor.month, 1).getDay();
    const daysInMonth = new Date(cursor.year, cursor.month + 1, 0).getDate();
    const cells = [];
    for (let i = 0; i < firstDay; i += 1) cells.push(null);
    for (let d = 1; d <= daysInMonth; d += 1) {
      const mm = String(cursor.month + 1).padStart(2, '0');
      const dd = String(d).padStart(2, '0');
      cells.push({ day: d, iso: `${cursor.year}-${mm}-${dd}` });
    }
    return cells;
  }, [cursor]);

  const prevMonth = () => {
    setCursor((c) => (c.month === 0 ? { year: c.year - 1, month: 11 } : { year: c.year, month: c.month - 1 }));
  };

  const nextMonth = () => {
    setCursor((c) => (c.month === 11 ? { year: c.year + 1, month: 0 } : { year: c.year, month: c.month + 1 }));
  };

  const dayEvents = eventsByDate[selectedDate] || [];
  const upcomingList = events.filter((e) => e.status === 'PUBLISHED').slice(0, 6);

  if (loading) return <LoadingSpinner label="Loading shared event calendar..." />;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* Monthly Calendar */}
      <div className="lg:col-span-2 card-surface p-5 sm:p-6">
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-2.5">
            <CalendarDays className="w-5 h-5 text-plum-700" />
            <h2 className="text-lg font-bold text-slate-900">
              {MONTH_NAMES[cursor.month]} {cursor.year}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={prevMonth}
              className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700"
              aria-label="Previous month"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => {
                setCursor({ year: 2026, month: 11 });
                setSelectedDate('2026-12-01');
              }}
              className="px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700"
            >
              Dec 2026
            </button>
            <button
              onClick={nextMonth}
              className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700"
              aria-label="Next month"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="grid grid-cols-7 gap-1 text-center text-xs font-semibold text-slate-500 mb-2">
          {WEEKDAYS.map((w) => (
            <div key={w} className="py-1">
              {w}
            </div>
          ))}
        </div>

        <div className="grid grid-cols-7 gap-1.5">
          {calendarCells.map((cell, idx) => {
            if (!cell) return <div key={`empty-${idx}`} className="h-20 sm:h-24 rounded-xl bg-slate-50/40" />;
            const list = eventsByDate[cell.iso] || [];
            const isSelected = selectedDate === cell.iso;
            return (
              <button
                key={cell.iso}
                onClick={() => setSelectedDate(cell.iso)}
                className={`h-20 sm:h-24 p-1.5 rounded-xl border text-left flex flex-col justify-between transition-colors ${
                  isSelected
                    ? 'border-plum-700 bg-plum-50/60 ring-2 ring-plum-600/20'
                    : 'border-slate-100 hover:border-plum-200 bg-white'
                }`}
              >
                <span
                  className={`text-xs font-semibold ${
                    isSelected ? 'text-plum-800' : 'text-slate-700'
                  }`}
                >
                  {cell.day}
                </span>
                <div className="space-y-0.5 overflow-hidden">
                  {list.slice(0, 2).map((ev) => (
                    <div
                      key={ev.event_id}
                      className={`px-1.5 py-0.5 rounded text-[10px] font-medium truncate ${
                        ev.visibility === 'ALL_WINGS'
                          ? 'bg-plum-700 text-white'
                          : 'bg-sage-600 text-white'
                      }`}
                    >
                      {ev.title}
                    </div>
                  ))}
                  {list.length > 2 && (
                    <div className="text-[10px] text-slate-500 font-medium pl-1">
                      +{list.length - 2} more
                    </div>
                  )}
                </div>
              </button>
            );
          })}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-plum-700 inline-block" /> All-Wings Event
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-sage-600 inline-block" /> Wing-Only Event
          </span>
        </div>
      </div>

      {/* Selected Date Details & Upcoming Events */}
      <div className="space-y-6">
        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Events on {selectedDate}
          </h3>
          {dayEvents.length === 0 ? (
            <p className="text-xs text-slate-500 mt-3">
              No events scheduled on this date. Select a highlighted date to inspect details.
            </p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {dayEvents.map((ev) => (
                <button
                  key={ev.event_id}
                  onClick={() => setSelectedEvent(ev)}
                  className="w-full text-left p-3.5 rounded-xl border border-slate-100 hover:border-plum-300 bg-plum-50/30 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold text-plum-700">{ev.wing_name}</span>
                    <span className="text-[11px] text-slate-500">
                      {ev.start_time} – {ev.end_time}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-slate-900 mt-1">{ev.title}</p>
                  <p className="text-xs text-slate-500 mt-1 flex items-center gap-1">
                    <MapPin className="w-3 h-3" /> {ev.venue}
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Upcoming Events List</h3>
          <div className="space-y-2.5">
            {upcomingList.map((ev) => (
              <button
                key={ev.event_id}
                onClick={() => {
                  setSelectedDate(ev.event_date);
                  setSelectedEvent(ev);
                }}
                className="w-full text-left p-3 rounded-xl border border-slate-100 hover:border-plum-200 transition-colors"
              >
                <p className="text-xs font-semibold text-slate-900 truncate">{ev.title}</p>
                <p className="text-[11px] text-slate-500 mt-0.5 flex items-center gap-1.5">
                  <Clock className="w-3 h-3 text-plum-600" />
                  {ev.event_date} ({ev.start_time}) • {ev.wing_name}
                </p>
              </button>
            ))}
          </div>
        </div>
      </div>

      <EventDetailModal event={selectedEvent} onClose={() => setSelectedEvent(null)} />
    </div>
  );
}
