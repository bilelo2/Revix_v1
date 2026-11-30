import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, auth, logout, ordersApi, post } from '../api';

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json' },
});
type Call = { url: string; init?: RequestInit };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('contratos Fase 3 no cliente', () => {
  it('faz refresh automático em 401 e repete a chamada uma única vez', async () => {
    sessionStorage.clear();
    auth.set('old-token', 'old-refresh');
    const calls: Call[] = [];
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), init });
      const url = String(input);
      if (url.includes('/auth/refresh')) {
        expect(String(init?.body)).toContain('old-refresh');
        expect((init?.headers as Record<string, string>).Authorization).toBeUndefined();
        return json({ token: 'new-token', refresh_token: 'new-refresh', expires_in: 3600, user: {} });
      }
      if (url.includes('/orders')) {
        const headers = init?.headers as Record<string, string>;
        if (headers.Authorization === 'Bearer old-token') return json({ detail: 'expirado' }, 401);
        return json({ items: [{ numero: '123' }], total: 1, limit: 10, offset: 0 });
      }
      return json({}, 404);
    }));

    const envelope = await ordersApi.list({ limit: 10 });
    expect(envelope.items).toHaveLength(1);
    expect(envelope.total).toBe(1);
    expect(auth.get()).toBe('new-token');
    expect(auth.getRefresh()).toBe('new-refresh');
    expect(calls.filter(call => call.url.includes('/orders'))).toHaveLength(2);
  });

  it('duas requisições 401 simultâneas disparam um único /auth/refresh', async () => {
    sessionStorage.clear();
    auth.set('expired', 'refresh-unico');
    let resolveRefresh!: (value: Response) => void;
    const gate = new Promise<Response>(resolve => { resolveRefresh = resolve; });
    const refreshBodies: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/auth/refresh')) {
        refreshBodies.push(String(init?.body));
        return gate; // mantém o refresh em voo para as duas chamadas convergirem
      }
      const headers = init?.headers as Record<string, string>;
      if (headers.Authorization === 'Bearer expired') return json({ detail: 'expirado' }, 401);
      return json({ items: [], total: 0, limit: 10, offset: 0 });
    }));

    const first = ordersApi.list({ limit: 1 });
    const second = ordersApi.list({ limit: 2 });
    await vi.waitFor(() => expect(refreshBodies).toHaveLength(1));
    resolveRefresh(json({ token: 'fresh', refresh_token: 'refresh-2', expires_in: 3600, user: {} }));
    await Promise.all([first, second]);

    expect(refreshBodies).toHaveLength(1);
    expect(auth.get()).toBe('fresh');
    expect(auth.getRefresh()).toBe('refresh-2');
  });

  it('/auth/refresh com 401 não reentra no interceptor', async () => {
    sessionStorage.clear();
    auth.set('expired', 'refresh-revogado');
    const calls: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls.push(url);
      return json({ detail: 'família revogada' }, 401);
    }));

    await expect(api('/orders')).rejects.toMatchObject({ status: 401 });
    expect(calls.filter(url => url.includes('/auth/refresh'))).toHaveLength(1);
    expect(auth.get()).toBeNull();
    expect(auth.getRefresh()).toBeNull();
  });

  it('envia o refresh_token no logout', async () => {
    sessionStorage.clear();
    auth.set('token-abc', 'refresh-xyz');
    let body = '';
    vi.stubGlobal('fetch', vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      body = String(init?.body || '');
      return json({ ok: true });
    }));
    await logout();
    expect(JSON.parse(body)).toEqual({ refresh_token: 'refresh-xyz' });
  });

  it('sem refresh, logout não chama a API (evita logout everywhere)', async () => {
    sessionStorage.clear();
    auth.set('apenas-token');
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    await expect(logout()).resolves.toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('logout com fetch rejeitado propaga erro de conexão', async () => {
    sessionStorage.clear();
    auth.set('token', 'refresh');
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline'); }));
    await expect(logout()).rejects.toMatchObject({ status: 0 });
  });

  it('gera Idempotency-Key em escritas', async () => {
    sessionStorage.clear();
    auth.set('token', 'refresh');
    let headers: Record<string, string> = {};
    vi.stubGlobal('fetch', vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      headers = (init?.headers || {}) as Record<string, string>;
      return json({ ok: true });
    }));
    await post('/orders', { cliente_nome: 'Cliente teste' });
    expect(headers['Idempotency-Key']).toMatch(/^revix-/);
  });

  it('listAll sinaliza truncamento quando o total excede o limite', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), 'http://localhost');
      const offset = Number(url.searchParams.get('offset') || 0);
      const limit = Number(url.searchParams.get('limit') || 50);
      const total = 450;
      const items = Array.from({ length: Math.max(0, Math.min(limit, total - offset)) }, (_, i) => ({ numero: String(offset + i + 1) }));
      return json({ items, total, limit, offset });
    }));

    const cortado = await ordersApi.listAll({ max: 100 });
    expect(cortado.items).toHaveLength(100);
    expect(cortado.total).toBe(450);
    expect(cortado.truncated).toBe(true);

    const completo = await ordersApi.listAll({ max: 1000 });
    expect(completo.items).toHaveLength(450);
    expect(completo.total).toBe(450);
    expect(completo.truncated).toBe(false);
  });
});
