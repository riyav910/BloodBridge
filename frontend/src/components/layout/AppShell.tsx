import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Building2,
  ClipboardCheck,
  Droplets,
  HeartHandshake,
  LayoutDashboard,
  LogOut,
  ShieldAlert,
} from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { ROLE_LABELS, cn } from '@/lib/utils';
import { Badge } from '@/components/ui/primitives';

const NAV_ITEMS = [
  { label: 'Requester Portal', path: '/dashboard/requester', icon: Activity, roles: ['requester', 'admin'] },
  { label: 'Donor Portal', path: '/dashboard/donor', icon: HeartHandshake, roles: ['donor', 'admin'] },
  { label: 'Blood Bank Ops', path: '/dashboard/institution', icon: Building2, roles: ['institution', 'admin'] },
  { label: 'Medical Verifier', path: '/dashboard/verifier', icon: ClipboardCheck, roles: ['verifier', 'admin'] },
  { label: 'Admin & Analytics', path: '/dashboard/admin', icon: ShieldAlert, roles: ['admin'] },
];

export const AppShell: React.FC<{
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}> = ({ title, subtitle, actions, children }) => {
  const { user, clearSession } = useAuthStore();
  const location = useLocation();
  const navigate = useNavigate();

  const visibleNav = NAV_ITEMS.filter((item) => !user || item.roles.includes(user.role));

  return (
    <div className="min-h-screen bg-clinical-surface flex">
      {/* Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-clinical-border bg-white">
        <Link to="/" className="h-16 px-5 flex items-center gap-2.5 border-b border-slate-100">
          <div className="h-9 w-9 rounded-xl bg-brand-600 text-white flex items-center justify-center shadow-soft">
            <Droplets className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-900 leading-none">BloodBridge</div>
            <div className="text-[11px] text-slate-500 mt-0.5">Emergency Coordination</div>
          </div>
        </Link>

        <nav className="flex-1 p-3 space-y-1">
          <div className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Workspaces
          </div>
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                className={cn(
                  'flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors',
                  active
                    ? 'bg-brand-50 text-brand-700 border border-brand-200/70'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </Link>
            );
          })}
          <div className="pt-4 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            System
          </div>
          <Link
            to="/"
            className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900"
          >
            <LayoutDashboard className="h-4 w-4 shrink-0" />
            Public Overview
          </Link>
        </nav>

        {user && (
          <div className="p-4 border-t border-slate-100 space-y-3">
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
              <div className="text-xs font-semibold text-slate-900 truncate">{user.fullName}</div>
              <div className="text-[11px] text-slate-500 truncate mt-0.5">{user.email}</div>
              <Badge tone="teal" className="mt-2">
                {ROLE_LABELS[user.role] || user.role}
              </Badge>
            </div>
            <button
              onClick={() => {
                clearSession();
                navigate('/login');
              }}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-xs font-medium text-slate-600 border border-slate-200 hover:bg-slate-50 transition-colors"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="min-h-16 bg-white/90 backdrop-blur border-b border-clinical-border px-5 lg:px-8 py-3 flex flex-wrap items-center justify-between gap-3 sticky top-0 z-20">
          <div>
            <h1 className="text-lg font-semibold text-slate-900 tracking-tight">{title}</h1>
            {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
          </div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <Badge tone="neutral" className="hidden sm:inline-flex">
              Synthetic Demo Mode
            </Badge>
            {actions}
          </div>
        </header>

        <main className="flex-1 p-5 lg:p-8 max-w-[1400px] w-full mx-auto space-y-6">
          {children}
        </main>
      </div>
    </div>
  );
};
