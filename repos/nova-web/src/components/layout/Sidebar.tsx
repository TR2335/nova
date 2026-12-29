import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { LuMessageCircle, LuSparkles, LuLibrary, LuSettings, LuUsers, LuDatabase } from 'react-icons/lu';
import { DiGoogleCloudPlatform } from "react-icons/di";
import { NAVIGATION_ITEMS } from '@/utils/constants';
import { useAuthStore } from '@/stores/authStore';
import type { NavigationItem } from '@/types';

interface NavItemProps {
  item: NavigationItem;
}

const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  'MessageCircle': LuMessageCircle,
  'Sparkles': LuSparkles,
  'Library': LuLibrary,
  'Database': LuDatabase,
  'Users': LuUsers,
  'Platform': DiGoogleCloudPlatform,
  'Settings': LuSettings
};

/**
 * Navigation item — NOVA Deep Space rail
 */
const NavItem: React.FC<NavItemProps> = ({ item }) => {
  const location = useLocation();
  const { t } = useTranslation();
  const isAIRoute = item.path.startsWith('/ai');
  const IconComponent = ICON_MAP[item.icon];

  return (
    <NavLink
      to={item.path}
      end={item.path === '/knowledge'}
      className={({ isActive }) => {
        const active = isActive || (isAIRoute && location.pathname.startsWith('/ai'));
        return `nova-nav-item p-2.5 rounded-xl border border-transparent flex items-center justify-center ${active ? 'active' : ''}`;
      }}
      title={t(item.title)}
    >
      {IconComponent && <IconComponent className="w-5 h-5" />}
    </NavLink>
  );
};

/**
 * Sidebar — NOVA Deep Space Edition
 * 深空霓虹导轨：发光 Logo 舱 / 蓝紫激活指示条 / 底部星轨装饰
 */
const Sidebar: React.FC = () => {
  const user = useAuthStore(state => state.user);
  const isAdmin = user?.role === 'admin';

  const filteredItems = NAVIGATION_ITEMS.filter(item => {
    if (!isAdmin && (item.id === 'channels' || item.id === 'ai')) {
      return false;
    }
    return true;
  });

  return (
    <aside className="nova-rail w-[72px] flex flex-col items-center py-5 space-y-5 shrink-0 relative z-20 overflow-hidden">
      {/* 顶部霓虹光带 */}
      <div className="absolute top-0 left-0 right-0 h-[2px] bg-gradient-to-r from-blue-500 via-violet-500 to-fuchsia-500 opacity-70" />

      {/* Logo 舱 */}
      <div className="relative mb-1">
        <div className="absolute -inset-2 rounded-2xl bg-indigo-500/25 blur-xl pointer-events-none" />
        <div className="relative w-11 h-11 rounded-xl border border-indigo-400/25 bg-slate-900/80 flex items-center justify-center shadow-[0_0_24px_-6px_rgba(99,102,241,0.7)]">
          <img src="/logo.svg?v=20261229" alt="Logo" className="w-8 h-8 object-contain object-center select-none" />
        </div>
      </div>

      {/* 分隔线 */}
      <div className="w-8 h-px bg-gradient-to-r from-transparent via-indigo-400/35 to-transparent" />

      {/* 导航 */}
      <nav className="flex flex-col items-center gap-2.5 w-full px-3">
        {filteredItems.map((item) => (
          <NavItem key={item.id} item={item} />
        ))}
      </nav>

      {/* 底部 SVG 星轨装饰 */}
      <div className="mt-auto relative w-full h-24 flex items-end justify-center overflow-hidden pointer-events-none">
        <svg viewBox="0 0 72 96" className="w-full h-full" aria-hidden="true">
          <defs>
            <linearGradient id="rail-arc" x1="0" y1="1" x2="1" y2="0">
              <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#a78bfa" stopOpacity="0" />
            </linearGradient>
          </defs>
          <circle cx="36" cy="112" r="52" fill="none" stroke="url(#rail-arc)" strokeWidth="1" />
          <circle cx="36" cy="112" r="36" fill="none" stroke="url(#rail-arc)" strokeWidth="0.8" strokeDasharray="3 6" />
          <circle cx="36" cy="60" r="2" fill="#a78bfa" opacity="0.7" />
        </svg>
      </div>
    </aside>
  );
};

export default Sidebar;
