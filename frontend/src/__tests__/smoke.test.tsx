import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import App from '../App';
import '../AppAutenticado'; // pré-carrega o chunk lazy nos testes

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json' },
});

describe('renderização (smoke)', () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  it('mostra a tela de login quando não há sessão', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/health')) return json({ ok: true, initialized: true });
      throw new Error('Chamada inesperada: ' + url);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);
    expect(await screen.findByText('Bem-vindo de volta')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Entrar/ })).toBeTruthy();
    expect(screen.getByText('Gestão de oficina de um jeito mais inteligente.')).toBeTruthy();
  });
});
