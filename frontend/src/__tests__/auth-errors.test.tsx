import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';
import '../AppAutenticado'; // pré-carrega o chunk lazy nos testes
import { auth, type User } from '../api';

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json' },
});

const user: User = {
  id: 1, username: 'admin', name: 'Admin', role: 'administrador', must_change: false,
  permissions: ['os.read', 'os.write', 'finance.read'], tenant_id: 1,
  tenant_slug: 'oficina-teste', tenant_nome: 'Oficina Teste', is_platform: false,
};

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  // jsdom não implementa ResizeObserver, usado pelo gráfico do dashboard.
  vi.stubGlobal('ResizeObserver', class {
    observe() { /* noop */ }
    unobserve() { /* noop */ }
    disconnect() { /* noop */ }
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('separação entre erro de credencial e sessão expirada', () => {
  it('401 de login da plataforma mantém o modo plataforma e os dados digitados', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/health')) return json({ ok: true, initialized: true });
      if (url.includes('/platform/login')) return json({ detail: 'credenciais inválidas' }, 401);
      return json({}, 404);
    }));

    render(<App />);
    await screen.findByText('Bem-vindo de volta');
    fireEvent.click(screen.getByRole('button', { name: 'Acesso da plataforma' }));
    fireEvent.change(screen.getByLabelText('Usuário da plataforma'), { target: { value: 'admin' } });
    fireEvent.change(screen.getByLabelText('Senha da plataforma'), { target: { value: 'senha-errada' } });
    fireEvent.click(screen.getByRole('button', { name: /Entrar na plataforma/ }));

    expect(await screen.findByText(/credenciais inválidas/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Voltar ao acesso da oficina' })).toBeTruthy();
    expect((screen.getByLabelText('Usuário da plataforma') as HTMLInputElement).value).toBe('admin');
    expect((screen.getByLabelText('Senha da plataforma') as HTMLInputElement).value).toBe('senha-errada');
  });

  it('401 de recuperação mantém o painel e a chave digitada', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/health')) return json({ ok: true, initialized: true });
      if (url.includes('/auth/recovery/confirm')) return json({ detail: 'chave inválida' }, 401);
      return json({}, 404);
    }));

    render(<App />);
    await screen.findByText('Bem-vindo de volta');
    fireEvent.click(screen.getByRole('button', { name: 'Esqueci minha senha' }));
    expect(await screen.findByText('Recuperação por chave')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Chave de recuperação'), { target: { value: 'ABCD-ABCD-ABCD-ABCD' } });
    fireEvent.change(screen.getByLabelText('Nova senha'), { target: { value: 'senha1234' } });
    fireEvent.click(screen.getByRole('button', { name: 'Redefinir senha' }));

    expect(await screen.findByText(/chave inválida/)).toBeTruthy();
    expect(screen.getByText('Recuperação por chave')).toBeTruthy();
    expect((screen.getByLabelText('Chave de recuperação') as HTMLInputElement).value).toBe('ABCD-ABCD-ABCD-ABCD');
  });

  it('401 de endpoint autenticado ainda encerra a sessão', async () => {
    auth.set('token-sem-refresh');
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/health')) return json({ ok: true, initialized: true });
      if (url.includes('/auth/me')) return json(user);
      if (url.includes('/orders')) return json({ detail: 'sessão expirada' }, 401);
      if (url.includes('/finance/summary')) return json({ summary: {} });
      return json({});
    }));

    render(<App />);
    await waitFor(() => expect(auth.get()).toBeNull());
    expect(await screen.findByText('Bem-vindo de volta')).toBeTruthy();
  });

  it('logout com fetch rejeitado ainda limpa token e refresh', async () => {
    auth.set('token-valido', 'refresh-valido');
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/health')) return json({ ok: true, initialized: true });
      if (url.includes('/auth/me')) return json(user);
      if (url.includes('/orders')) {
        const target = new URL(String(input), 'http://localhost');
        const limit = Number(target.searchParams.get('limit') || 50);
        const offset = Number(target.searchParams.get('offset') || 0);
        return json({ items: [], total: 0, limit, offset });
      }
      if (url.includes('/finance/summary')) return json({ summary: {} });
      if (url.includes('/auth/logout')) throw new Error('rede indisponível');
      return json({});
    }));

    render(<App />);
    await screen.findByTitle('Sair');
    fireEvent.click(screen.getByTitle('Sair'));

    await waitFor(() => expect(screen.getByText('Bem-vindo de volta')).toBeTruthy());
    expect(auth.get()).toBeNull();
    expect(auth.getRefresh()).toBeNull();
  });
});
