import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import WhatsAppOrder from '../WhatsAppOrder';
import { printOrder } from '../printOrder';
import { emptyOrder, formatDate } from '../types';

afterEach(() => { vi.restoreAllMocks(); });

describe('identidade da oficina e datas', () => {
  it('usa o branding na mensagem de WhatsApp e mantém o aviso fiscal', () => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => null);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const order = { ...emptyOrder, numero: 'OS-9', cliente_tel: '(86) 99999-9999', status: 'PRONTO' };
    render(<WhatsAppOrder order={order} branding={{ nome: 'Oficina do Zé', telefone: '', endereco: '', logo: '/logo.png' }} />);

    fireEvent.click(screen.getByRole('button', { name: 'WhatsApp cliente' }));
    const url = String(open.mock.calls[0][0]);
    expect(url).toContain(encodeURIComponent('Aqui é a Oficina do Zé'));
    expect(url).toContain(encodeURIComponent('não substitui documento fiscal'));
    expect(url).not.toContain('BG Performance');
  });

  it('imprime com nome, telefone, endereço e logo do branding', () => {
    const html: string[] = [];
    const popup = {
      document: { open: vi.fn(), write: (value: string) => html.push(value), close: vi.fn() },
    };
    const open = vi.spyOn(window, 'open').mockReturnValue(popup as unknown as Window);
    const order = {
      ...emptyOrder, numero: 'OS-42', data: '2026-05-06', cliente_nome: 'Ana',
      pecas_lista: [], servicos_lista: [],
    };
    printOrder(order, {
      nome: 'Oficina Nova', telefone: '(11) 2222-3333',
      endereco: 'Rua das Flores, 10', logo: 'https://cdn.example.com/logo.png',
    });

    expect(open).toHaveBeenCalled();
    const page = html.join('');
    expect(page).toContain('Oficina Nova');
    expect(page).toContain('(11) 2222-3333');
    expect(page).toContain('Rua das Flores, 10');
    expect(page).toContain('https://cdn.example.com/logo.png');
    expect(page).toContain('06/05/2026');
    expect(page).toContain('Não substitui documento fiscal');
    expect(page).not.toContain('BG Performance');
    expect(page).not.toContain('99469-3898');
  });

  it('converte datas ISO para dd/mm/aaaa na exibição', () => {
    expect(formatDate('2026-03-07')).toBe('07/03/2026');
    expect(formatDate('2026-12-31T10:20:00')).toBe('31/12/2026');
    expect(formatDate('07/03/2026')).toBe('07/03/2026');
    expect(formatDate('')).toBe('');
  });
});
