import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import AuthImage from '../components/AuthImage';
import PhotoGallery from '../components/PhotoGallery';
import { photoPath } from '../api';

const fetchPhoto = vi.hoisted(() => vi.fn());
vi.mock('../api', async (orig) => ({ ...(await orig<typeof import('../api')>()), fetchPhoto }));

let counter = 0;
beforeEach(() => {
  counter = 0;
  fetchPhoto.mockReset();
  fetchPhoto.mockImplementation(async () => new Blob(['x'], { type: 'image/png' }));
  URL.createObjectURL = vi.fn(() => `blob:fake-${++counter}`) as any;
  URL.revokeObjectURL = vi.fn() as any;
});
afterEach(cleanup);

describe('AuthImage', () => {
  it('gera blob URL e revoga ao desmontar', async () => {
    const { unmount } = render(<AuthImage id="3/a.png" alt="foto" />);
    expect(screen.getByRole('status')).toBeTruthy();
    const img = await screen.findByAltText('foto');
    expect(img.getAttribute('src')).toBe('blob:fake-1');
    expect(fetchPhoto).toHaveBeenCalledWith('3/a.png');
    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:fake-1');
  });

  it('mostra placeholder de erro quando a busca falha', async () => {
    fetchPhoto.mockRejectedValueOnce(new Error('404'));
    render(<AuthImage id="3/x.png" alt="foto" />);
    expect(await screen.findByText('Foto indisponível')).toBeTruthy();
  });
});

describe('photoPath', () => {
  it('codifica cada segmento e mantém a barra do tenant', () => {
    expect(photoPath('3/a b.png')).toBe('/photos/3/a%20b.png');
  });
});

describe('PhotoGallery', () => {
  it('abre o visualizador, navega, amplia e fecha com Esc', async () => {
    render(<PhotoGallery fotos={['3/a.png', '3/b.png', '3/c.png']} />);
    fireEvent.click(screen.getByRole('button', { name: 'Abrir foto 2 de 3' }));
    expect(await screen.findByText('Foto 2 de 3')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Próxima foto' }));
    expect(screen.getByText('Foto 3 de 3')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Próxima foto' }));
    expect(screen.getByText('Foto 1 de 3')).toBeTruthy();
    fireEvent.keyDown(document, { key: 'ArrowLeft' });
    expect(screen.getByText('Foto 3 de 3')).toBeTruthy();
    const zoom = screen.getByRole('button', { name: 'Ampliar foto' });
    fireEvent.click(zoom);
    expect(screen.getByRole('button', { name: 'Reduzir foto' })).toBeTruthy();
    await waitFor(() => expect(screen.getByRole('link', { name: /Baixar/ }).getAttribute('download')).toBe('c.png'));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByText('Foto 3 de 3')).toBeNull();
  });
});
