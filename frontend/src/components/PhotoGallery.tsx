import React, { useCallback, useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, X } from 'lucide-react';
import AuthImage from './AuthImage';
import Modal from './Modal';

export const photoFileName = (id: string) => id.split('/').filter(Boolean).pop() || 'foto';

export function PhotoViewer({ fotos, start, onClose }: { fotos: string[]; start: number; onClose: () => void }) {
  const [index, setIndex] = useState(Math.min(Math.max(start, 0), Math.max(fotos.length - 1, 0)));
  const [zoom, setZoom] = useState(false);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const total = fotos.length;
  const go = useCallback((delta: number) => {
    setZoom(false);
    setIndex(i => (i + delta + total) % total);
  }, [total]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [go]);

  if (!total) return null;
  const id = fotos[index];
  return <Modal titleId="photo-viewer-title" onClose={onClose} className="photo-viewer">
    <div className="modal-header">
      <h2 id="photo-viewer-title">Foto {index + 1} de {total}</h2>
      <div className="photo-actions">
        {blobUrl
          ? <a className="btn small" href={blobUrl} download={photoFileName(id)}><Download size={14} /> Baixar</a>
          : <span className="btn small" aria-disabled="true">Baixar</span>}
        <button type="button" className="icon-button" aria-label="Fechar visualizador" onClick={onClose}><X size={20} /></button>
      </div>
    </div>
    <div className="photo-stage">
      {total > 1 && <button type="button" className="photo-nav prev" aria-label="Foto anterior" onClick={() => go(-1)}><ChevronLeft size={28} /></button>}
      <button type="button" className={'photo-zoom' + (zoom ? ' zoomed' : '')} aria-pressed={zoom}
        aria-label={zoom ? 'Reduzir foto' : 'Ampliar foto'} onClick={() => setZoom(z => !z)}>
        <AuthImage key={id} id={id} alt={`Foto ${index + 1} da OS`} className="photo-full" onUrl={setBlobUrl} />
      </button>
      {total > 1 && <button type="button" className="photo-nav next" aria-label="Próxima foto" onClick={() => go(1)}><ChevronRight size={28} /></button>}
    </div>
  </Modal>;
}

export default function PhotoGallery({ fotos, onRemove }: { fotos: string[]; onRemove?: (id: string) => void }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!fotos.length) return <small className="muted">Nenhuma foto anexada.</small>;
  return <>
    <ul className="photo-grid" aria-label="Fotos da OS">
      {fotos.map((id, i) => <li key={id}>
        <button type="button" className="photo-thumb" aria-label={`Abrir foto ${i + 1} de ${fotos.length}`} onClick={() => setOpen(i)}>
          <AuthImage id={id} alt={`Miniatura da foto ${i + 1}`} />
        </button>
        {onRemove && <button type="button" className="btn small" aria-label={`Remover foto ${i + 1}`}
          onClick={() => { if (window.confirm('Remover esta foto da OS?')) onRemove(id); }}>Remover</button>}
      </li>)}
    </ul>
    {open !== null && <PhotoViewer fotos={fotos} start={open} onClose={() => setOpen(null)} />}
  </>;
}
