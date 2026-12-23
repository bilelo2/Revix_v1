import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

const api = vi.fn();
const post = vi.fn((..._a: unknown[]) => Promise.resolve({ id: 7 }));
const put = vi.fn((..._a: unknown[]) => Promise.resolve({}));
vi.mock('../api', () => ({
  api: (...a: unknown[]) => api(...a), post: (...a: unknown[]) => post(...a), put: (...a: unknown[]) => put(...a),
}));
import Suporte from '../pages/Suporte';
import { PlatformAdmins, PlatformAssinaturas } from '../pages/PlatformPainel';

const conversa = { id: 3, assunto: 'Erro no estoque', categoria: 'reclamacao', status: 'aberto', criada_por: 'Ana', atualizada_em: '2026-12-20T10:00:00+00:00',
  nao_lida_plataforma: true, nao_lida_oficina: false, oficina: 'Oficina A', slug: 'oficina-a' };
const thread = { ...conversa, mensagens: [{ id: 1, autor_tipo: 'oficina', autor: 'Ana', texto: 'Não consigo lançar nota.', criada_em: '2026-12-20T10:00:00+00:00' }] };

describe('Suporte', () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it('plataforma vê a caixa de entrada com não lidas, abre a conversa e responde', async () => {
    api.mockImplementation((url: string) => Promise.resolve(url.startsWith('/platform/suporte/3') ? thread : [conversa]));
    render(<Suporte modo="plataforma" notify={vi.fn()} />);
    fireEvent.click(await screen.findByText('Erro no estoque'));
    expect(await screen.findByText('Não consigo lançar nota.')).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('Escreva sua resposta'), { target: { value: 'Vamos verificar.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar' }));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/platform/suporte/3/mensagens', { texto: 'Vamos verificar.' }));
  });

  it('oficina abre uma conversa com categoria e assunto', async () => {
    api.mockImplementation((url: string) => Promise.resolve(url === '/suporte/conversas' ? [] : { ...thread, id: 7 }));
    render(<Suporte modo="oficina" notify={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Nova conversa' }));
    fireEvent.change(screen.getByLabelText('Categoria'), { target: { value: 'reclamacao' } });
    fireEvent.change(screen.getByLabelText('Assunto'), { target: { value: 'Lentidão' } });
    fireEvent.change(screen.getByLabelText('Mensagem'), { target: { value: 'O site está lento.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar' }));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/suporte/conversas', { assunto: 'Lentidão', categoria: 'reclamacao', texto: 'O site está lento.' }));
  });
});

describe('Painel da plataforma', () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it('administradores: lista, desativa e mostra erro do servidor', async () => {
    api.mockResolvedValue([{ id: 1, username: 'plataforma', nome: 'Plataforma', email: '', ativo: true, trocar_senha: false }]);
    post.mockRejectedValueOnce(new Error('Você não pode desativar a própria conta.'));
    render(<PlatformAdmins notify={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Desativar' }));
    expect(await screen.findByText('Você não pode desativar a própria conta.')).toBeTruthy();
    expect(post).toHaveBeenCalledWith('/platform/admins/1/ativo', { ativo: false });
  });

  it('assinaturas: mostra situação e atraso de cada oficina', async () => {
    api.mockImplementation((url: string) => Promise.resolve(url === '/platform/planos' ? [{ id: 1, nome: 'Básico', preco: 99.9, ativo: true }]
      : [{ tenant_id: 5, slug: 'oficina-a', nome: 'Oficina A', ativo: true, plano: 'Básico', proximo_vencimento: '2026-12-10', dias_para_vencer: -13, situacao: 'ATRASADA' }]));
    const abrir = vi.fn();
    render(<PlatformAssinaturas notify={vi.fn()} onAbrirOficina={abrir} />);
    expect(await screen.findByText('Atrasada')).toBeTruthy();
    expect(screen.getByText('13 dia(s) em atraso')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Abrir' }));
    expect(abrir).toHaveBeenCalledWith(5);
  });
});
