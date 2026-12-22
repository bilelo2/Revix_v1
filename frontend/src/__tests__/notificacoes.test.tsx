import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

const api = vi.fn();
const post = vi.fn((..._a: unknown[]) => Promise.resolve({}));
vi.mock('../api', () => ({ api: (...a: unknown[]) => api(...a), post: (...a: unknown[]) => post(...a) }));
import Notificacoes from '../components/Notificacoes';

const resposta = {
  nao_lidas: 2,
  itens: [
    { id: 2, tipo: 'os_status', titulo: 'O.S. 00004: Em execução → Pronto', texto: 'Alterado por Ana', os_numero: '00004', criada_em: new Date().toISOString(), lida: false },
    { id: 1, tipo: 'vencimento', titulo: 'Conta vence hoje: Aluguel', texto: 'R$ 1.500,50 · vencimento 22/12', os_numero: '', criada_em: null, lida: false },
  ],
};

describe('Notificacoes', () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it('mostra o contador e leva à tela certa ao abrir um aviso', async () => {
    api.mockResolvedValue(resposta);
    const ir = vi.fn();
    render(<Notificacoes onNavigate={ir} />);
    const sino = await screen.findByRole('button', { name: /2 não lidos/ });
    fireEvent.click(sino);
    fireEvent.click(await screen.findByText('Conta vence hoje: Aluguel'));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/notificacoes/1/lida', {}));
    expect(ir).toHaveBeenCalledWith('finance');
  });

  it('marca todas como lidas', async () => {
    api.mockResolvedValue(resposta);
    render(<Notificacoes onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: /não lidos/ }));
    fireEvent.click(await screen.findByText(/Marcar todas/));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/notificacoes/lidas', {}));
  });
});
