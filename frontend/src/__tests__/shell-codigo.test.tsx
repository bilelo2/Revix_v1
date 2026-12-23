import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';

vi.mock('../api', () => ({ api: () => Promise.resolve({ itens: [], nao_lidas: 0 }), post: () => Promise.resolve({}) }));
import Shell from '../components/Shell';

const user: any = { id: 1, username: 'maria', name: 'Maria', role: 'administrador', active: true, must_change: false,
  tenant_id: 2, tenant_slug: 'oficina-centro', tenant_nome: 'Oficina Centro', is_platform: false, permissions: [] };

describe('Shell', () => {
  afterEach(cleanup);
  it('mostra o código da oficina', () => {
    render(<Shell user={user} branding={null} page="dashboard" menu={false} can={() => true}
      onNavigate={() => {}} onToggleMenu={() => {}} onRefresh={() => {}} onLogout={() => {}}>x</Shell>);
    expect(screen.getAllByText('oficina-centro').length).toBeGreaterThan(0);
  });
  it('não mostra código na plataforma', () => {
    render(<Shell user={{ ...user, tenant_slug: null, is_platform: true }} branding={null} page="tenants" menu={false}
      can={() => true} onNavigate={() => {}} onToggleMenu={() => {}} onRefresh={() => {}} onLogout={() => {}}>x</Shell>);
    expect(screen.queryByText(/Código:/)).toBeNull();
  });
});
