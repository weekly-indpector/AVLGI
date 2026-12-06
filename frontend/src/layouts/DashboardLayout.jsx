import React, { useState } from 'react';
import {
  Bell,
  Building2,
  CalendarDays,
  CalendarRange,
  LayoutDashboard,
  LogOut,
  Menu,
  UserCheck,
  UserCircle2,
  Users,
  X,
} from 'lucide-react';
import AvlgiLogo from '../assets/AvlgiLogo';
import Avatar from '../components/Avatar';
import { useAuth } from '../context/AuthContext';

const ROLE_LABELS = {
  SUPER_ADMIN: 'Super Admin',
  WING_ADMIN: 'Wing Admin',
  MEMBER: 'Member',
};

export default function DashboardLayout({ activePage, onNavigate, children }) {
  const { user, unreadCount, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isAdmin = user?.role === 'SUPER_ADMIN' || user?.role === 'WING_ADMIN';

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'directory', label: 'View Members', icon: Users },
    ...(isAdmin ? [{ id: 'approvals', label: 'Approvals', icon: UserCheck }] : []),
    { id: 'wings', label: user?.role === 'SUPER_ADMIN' ? 'Wings & Admins' : '14 Wings', icon: Building2 },
    { id: 'events', label: 'Events', icon: CalendarRange },
    { id: 'calendar', label: 'Event Calendar', icon: CalendarDays },
    { id: 'notifications', label: 'Notifications', icon: Bell, badge: unreadCount },
    { id: 'profile', label: 'My Profile', icon: UserCircle2 },
  ];

  const handleNav = (id) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white border-r border-slate-200/80">
      <div className="px-5 py-5 border-b border-slate-100 flex items-center justify-between">
        <AvlgiLogo size={36} showText />
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-slate-700"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => handleNav(item.id)}
              className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                active
                  ? 'bg-plum-700 text-white shadow-sm'
                  : 'text-slate-600 hover:bg-plum-50 hover:text-plum-800'
              }`}
            >
              <span className="flex items-center gap-3">
                <Icon className="w-4 h-4 shrink-0" />
                {item.label}
              </span>
              {item.badge > 0 && (
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    active ? 'bg-white text-plum-800' : 'bg-plum-100 text-plum-800'
                  }`}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-100 bg-slate-50/70">
        <div className="flex items-center gap-3">
          <Avatar
            name={user?.full_name}
            initials={user?.initials}
            color={user?.avatar_color}
            size="md"
          />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-900 truncate">{user?.full_name}</p>
            <p className="text-xs text-slate-500 truncate">
              {ROLE_LABELS[user?.role] || user?.role} • {user?.wing_name || 'HQ'}
            </p>
          </div>
        </div>
        <button
          onClick={logout}
          className="mt-3 w-full flex items-center justify-center gap-2 py-2 px-3 rounded-xl border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-200 hover:text-rose-700 text-xs font-medium text-slate-600 transition-colors"
        >
          <LogOut className="w-3.5 h-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#FAF8F9]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-68 max-w-[80vw] h-full">{sidebarContent}</div>
          <div className="flex-1 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-slate-200/80 px-4 sm:px-8 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-base sm:text-lg font-semibold text-slate-900 capitalize">
                {navItems.find((i) => i.id === activePage)?.label || 'AVLGI'}
              </h1>
              <p className="text-xs text-slate-500 hidden sm:block">
                {user?.member_id} • {ROLE_LABELS[user?.role]}
                {user?.wing_name ? ` — ${user.wing_name}` : ''}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => handleNav('notifications')}
              className="relative p-2 rounded-xl border border-slate-200 bg-white hover:bg-plum-50 text-slate-600 transition-colors"
              title="Notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-plum-700 text-white text-[10px] font-bold flex items-center justify-center">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>
            <button
              onClick={() => handleNav('profile')}
              className="hidden sm:flex items-center gap-2 pl-2 pr-3 py-1 rounded-full border border-slate-200 bg-white hover:border-plum-300 transition-colors"
            >
              <Avatar
                name={user?.full_name}
                initials={user?.initials}
                color={user?.avatar_color}
                size="sm"
              />
              <span className="text-xs font-medium text-slate-700">{user?.full_name}</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
