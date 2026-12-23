import React from 'react';
import { Building2, CreditCard, LifeBuoy, UserCog, ChevronRight, ClipboardCheck, ClipboardList, LayoutDashboard, Package, LogOut, Menu, RefreshCw, ShieldCheck, Users, Wallet, X } from 'lucide-react';
import { roleLabel } from '../ux';
import Notificacoes from './Notificacoes';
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
    { id: 'checklist', name: 'Checklist', icon: ClipboardCheck, visible: can('os.read') && !user.is_platform },
    { id: 'estoque', name: 'Estoque', icon: Package, visible: can('estoque.read') && !user.is_platform },
    { id: 'finance', name: 'Financeiro', icon: Wallet, visible: can('finance.read') && !user.is_platform },
    { id: 'users', name: 'Usuários', icon: Users, visible: user.role === 'administrador' && !user.is_platform },
    { id: 'audit', name: 'Auditoria', icon: ShieldCheck, visible: can('backup') && !user.is_platform },
    { id: 'suporte', name: 'Suporte', icon: LifeBuoy, visible: !user.is_platform && (user.role === 'administrador' || user.role === 'gerente') },
    { id: 'tenants', name: 'Oficinas', icon: Building2, visible: !!user.is_platform },
    { id: 'assinaturas', name: 'Assinaturas', icon: CreditCard, visible: !!user.is_platform },
    { id: 'admins', name: 'Administradores', icon: UserCog, visible: !!user.is_platform },
    { id: 'suporte', name: 'Suporte', icon: LifeBuoy, visible: !!user.is_platform },
  ].filter(item => item.visible);

  return <div className="app-shell">
    <aside className={'sidebar ' + (menu ? 'opened' : '')}>
      <div className="brand"><img src={branding?.logo || '/logo.png'} alt="" />
        <span><strong>{branding?.nome || 'Revix'}</strong>
          <small>{branding?.telefone || 'WORKSHOP MANAGER'}</small>
          {user.tenant_slug && <small className="shop-code">Código: <b>{user.tenant_slug}</b></small>}</span></div>
      <div className="nav-section">MENU PRINCIPAL</div>
      <nav>{nav.map(item => <button key={item.id} className={'nav-link ' + (page === item.id ? 'selected' : '')}
        aria-current={page === item.id ? 'page' : undefined} onClick={() => onNavigate(item.id)}><item.icon size={19} />{item.name}</button>)}</nav>
      <div className="sidebar-bottom"><div className="user-circle">{user.name[0]?.toUpperCase()}</div>
        <div className="user-info"><strong>{user.name}</strong><small>{roleLabel(user.role)}</small></div>
        <button className="icon-button side-logout" title="Sair" aria-label="Sair" onClick={onLogout}><LogOut size={19} /></button>
      </div>
    </aside>
    <main className="main"><header className="topbar">
      <button className="icon-button mobile-menu" aria-label={menu ? 'Fechar menu' : 'Abrir menu'} aria-expanded={menu} onClick={onToggleMenu}>{menu ? <X /> : <Menu />}</button>
      <div className="crumb"><span className="crumb-extra">
        {(branding?.nome || 'Revix') !== (user.tenant_nome || 'Plataforma') && <>{branding?.nome || 'Revix'} <ChevronRight size={14} /></>}
        <strong>{user.tenant_nome || 'Plataforma'}</strong> <ChevronRight size={14} /></span>
        {user.tenant_slug && <span className="shop-pill" title="Código usado no login da oficina">Código: <b>{user.tenant_slug}</b></span>}
        <strong>{nav.find(item => item.id === page)?.name}</strong>
      </div>
      <div className="top-actions"><span className="online"><span /> Sistema conectado</span>
        {!user.is_platform && <Notificacoes onNavigate={onNavigate} />}
        <button className="icon-button" onClick={onRefresh} title="Atualizar" aria-label="Atualizar dados"><RefreshCw size={18} /></button></div>
    </header>
      <section className="content">
        {children}
      </section>
    </main>
  </div>;
}
