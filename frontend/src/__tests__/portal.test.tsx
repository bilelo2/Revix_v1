import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import PublicPortal from '../pages/PublicPortal';

const payload = {
  tipo: 'OS', placa: 'ABC1D23',
  oficina: { nome: 'Oficina A', telefone: '11988887777', logo: '/logo.png' },
  veiculo: { marca: 'Ford', modelo: 'Ka', placa: 'ABC1D23', cor: 'Azul', km: '10' },
  numero_os: '00001', status: 'ORÇAMENTO', status_label: 'ORÇAMENTO', data_os: '2026-11-29',
  linha_tempo: [{ data: '2026-11-29', titulo: 'Ordem registrada', descricao: '' }],
  defeito: 'Barulho', diagnostico: '', previsao: '', observacoes: '',
  pecas: [{ descricao: 'Peça A', qtd: 2, valor_unitario: 10, total: 20 }],
  servicos: [], subtotal: 20, desconto_aplicado: 5, total: 15,
  orcamento: true, aviso_orcamento: 'Orçamento sujeito a alteração.',
  aviso_fiscal: 'Este documento não substitui documento fiscal.',
  fotos: [], whatsapp: null, base_url: 'http://testserver',
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); window.history.pushState({}, '', '/'); });

describe('portal público', () => {
  it('busca JSON sem sessão nem Authorization e mostra os valores', async () => {
    window.history.pushState({}, '', '/v/token-publico');
    const buscar = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify(payload), { status: 200,
        headers: { 'Content-Type': 'application/json' } }));
    render(<PublicPortal />);
    expect(await screen.findByText('R$ 15,00')).toBeTruthy();
    expect(screen.getByText('ORÇAMENTO')).toBeTruthy();
    expect(screen.getByText('Orçamento sujeito a alteração.')).toBeTruthy();
    expect(screen.getByText('Este documento não substitui documento fiscal.')).toBeTruthy();
    const [url, init] = buscar.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/v/token-publico');
    const cabecalhos = init.headers as Record<string, string>;
    expect(cabecalhos.Accept).toBe('application/json');
    expect(cabecalhos.Authorization).toBeUndefined();
    expect(init.credentials).toBe('omit');
  });

  it('404 e 410 mostram a mesma mensagem genérica', async () => {
    window.history.pushState({}, '', '/v/token-invalido');
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response('{"detail":"Link indisponível."}', { status: 410,
        headers: { 'Content-Type': 'application/json' } }));
    render(<PublicPortal />);
    expect(await screen.findByText('Link indisponível ou expirado.')).toBeTruthy();
  });
});
