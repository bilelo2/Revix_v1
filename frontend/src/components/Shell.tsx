import React from 'react';
import { Building2, ChevronRight, ClipboardList, LayoutDashboard, LogOut, Menu, RefreshCw, ShieldCheck, Users, Wallet, X } from 'lucide-react';
import type { Branding, User } from '../types';

export default function Shell({ user, branding, page, menu, children, can, onNavigate, onToggleMenu, onRefresh, onLogout }: {
  user: User;
  branding: Branding | null;
  page: string;
  menu: boolean;
  children: React.ReactNode;
  can: (permission: string) => boolean;
  onNavigate: (page: string) => void;
  onToggleMenu: () => void;
  onRefresh: () => void;
  onLogout: () => void;
}) {
  const nav = [
    { id: 'dashboard', name: 'Visão geral', icon: LayoutDashboard, visible: can('os.read') && !user.is_platform },
    { id: 'orders', name: 'Ordens de serviço', icon: ClipboardList, visible: can('os.read') && !user.is_platform },
    { id: 'finance', name: 'Financeiro', icon: Wallet, visible: can('finance.read') && !user.is_platform },
    { id: 'users', name: 'Usuários', icon: Users, visible: user.role === 'administrador' && !user.is_platform },
    { id: 'audit', name: 'Auditoria', icon: ShieldCheck, visible: can('backup') && !user.is_platform },
    { id: 'tenants', name: 'Oficinas', icon: Building2, visible: !!user.is_platform },
  ].filter(item => item.visible);

  return <div className="app-shell">
    <aside className={'sidebar ' + (menu ? 'opened' : '')}>
      <div className="brand"><img className="revix-brand-logo" src="/revix-logo.svg" alt="Revix" />{branding?.logo && <img className="workshop-logo" src={branding.logo} alt="" />}
        <span><strong>{branding?.nome || 'Revix'}</strong>
          <small>{branding?.telefone || 'WORKSHOP MANAGER'}</small></span></div>
      <div className="nav-section">MENU PRINCIPAL</div>
      <nav>{nav.map(item => <button key={item.id} className={'nav-link ' + (page === item.id ? 'selected' : '')}
        onClick={() => onNavigate(item.id)}><item.icon size={19} />{item.name}</button>)}</nav>
      <div className="sidebar-bottom"><div className="user-circle">{user.name[0]?.toUpperCase()}</div>
        <div className="user-info"><strong>{user.name}</strong><small>{user.role}</small></div>
        <button className="icon-button side-logout" title="Sair" onClick={onLogout}><LogOut size={19} /></button>
      </div>
    </aside>
    <main className="main"><header className="topbar">
      <button className="icon-button mobile-menu" onClick={onToggleMenu}>{menu ? <X /> : <Menu />}</button>
      <div className="crumb">{branding?.nome || 'Revix'} <ChevronRight size={14} />
        <strong>{user.tenant_nome || 'Plataforma'}</strong> <ChevronRight size={14} />
        <strong>{nav.find(item => item.id === page)?.name}</strong>
        {branding?.telefone && <><ChevronRight size={14} /><small>{branding.telefone}</small></>}
      </div>
      <div className="top-actions"><span className="online"><span /> Sistema conectado</span>
        <button className="icon-button" onClick={onRefresh} title="Atualizar"><RefreshCw size={18} /></button></div>
    </header>
      <section className="content">
        {children}
      </section>
    </main>
  </div>;
}
