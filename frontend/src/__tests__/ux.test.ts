import { beforeEach, describe, expect, it } from 'vitest';
import {
  clearOrderDraft, currentMonth, errMsg, formatDateTime, loadOrderDraft, monthlyTotals, orderBalance, pageFromHash,
  plateMask, resolvePage, roleLabel, saveOrderDraft, shiftMonth, validateOrder,
} from '../ux';
import { emptyOrder, type User } from '../types';

const user = (over: Partial<User> = {}): User => ({
  id: 1, username: 'a', name: 'A', role: 'atendimento', must_change: false, permissions: ['os.read'],
  tenant_id: 1, tenant_slug: 't', tenant_nome: 'T', is_platform: false, ...over,
});

describe('helpers de usabilidade', () => {
  beforeEach(() => sessionStorage.clear());

  it('plateMask coloca em maiúsculas, remove traço e limita a 7', () => {
    expect(plateMask('abc-1d23')).toBe('ABC1D23');
    expect(plateMask('abc1d23xx')).toBe('ABC1D23');
  });
  it('roleLabel mostra perfis em português com acento', () => {
    expect(roleLabel('mecanico')).toBe('Mecânico');
    expect(roleLabel('desconhecido')).toBe('desconhecido');
  });
  it('totais do mês filtram por período', () => {
    const t = monthlyTotals(
      [{ data: '2026-12-02', valor: 100 }, { data: '2026-11-30', valor: 50 }],
      [{ data: '2026-12-05', valor: 20, tipo: 'ENTRADA' }, { data: '2026-12-06', valor: 30, tipo: 'SAÍDA' }],
      [{ data: '2026-12-01' }, { data: '2026-11-01' }], '2026-12');
    expect(t).toMatchObject({ recebido: 100, entradas: 20, saidas: 30, saldo: 90, osCriadas: 1 });
  });
  it('shiftMonth atravessa o ano', () => {
    expect(shiftMonth('2026-01', -1)).toBe('2025-12');
    expect(shiftMonth('2026-12', 1)).toBe('2027-01');
    expect(currentMonth(new Date(2026, 11, 20))).toBe('2026-12');
  });
  it('saldo da OS desconta pagamentos', () => {
    expect(orderBalance({ numero: '7', total: 450 }, [{ numero_os: '7', valor: 200 }, { numero_os: '8', valor: 99 }])).toBe(250);
    expect(orderBalance({ numero: '7', total: 100 }, [{ numero_os: '7', valor: 300 }])).toBe(0);
  });
  it('valida nome do cliente', () => {
    expect(validateOrder({ cliente_nome: '  ' }).cliente_nome).toMatch(/nome do cliente/);
    expect(validateOrder({ cliente_nome: 'Ana' })).toEqual({});
  });
  it('rascunho da OS: salva, recupera e limpa; ignora rascunho vazio', () => {
    saveOrderDraft('t', { ...emptyOrder });
    expect(loadOrderDraft('t')).toBeNull();
    saveOrderDraft('t', { ...emptyOrder, cliente_nome: 'Ana' });
    expect(loadOrderDraft('t')?.cliente_nome).toBe('Ana');
    expect(loadOrderDraft('outra')).toBeNull();
    clearOrderDraft('t');
    expect(loadOrderDraft('t')).toBeNull();
  });
  it('navegação por hash respeita permissões', () => {
    expect(pageFromHash('#/orders')).toBe('orders');
    expect(pageFromHash('#/xx')).toBeNull();
    expect(resolvePage(user(), 'finance')).toBe('dashboard');
    expect(resolvePage(user({ permissions: ['os.read', 'finance.read'] }), 'finance')).toBe('finance');
    expect(resolvePage(user({ permissions: ['os.read'] }), 'estoque')).toBe('dashboard');
    expect(resolvePage(user({ permissions: ['os.read', 'estoque.read'] }), 'estoque')).toBe('estoque');
    expect(resolvePage(user({ is_platform: true }), 'orders')).toBe('tenants');
  });
  it('errMsg remove prefixo técnico', () => {
    expect(errMsg(new Error('ApiError: Sessão expirada'))).toBe('Sessão expirada');
  });
  it('formatDateTime trata UTC sem fuso e valores ausentes', () => {
    expect(formatDateTime(null)).toBe('—');
    expect(formatDateTime('lixo')).toBe('lixo');
    expect(formatDateTime('2026-12-20T12:00:00Z')).toMatch(/^20\/12\/2026 \d{2}:\d{2}$/);
  });
});
