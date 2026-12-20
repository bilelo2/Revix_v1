import React, { useEffect, useRef, useState } from 'react';
import { fetchPhoto } from '../api';

type Props = {
  /** Identificador da foto: "<tenant_id>/<arquivo>". */
  id: string;
  alt: string;
  className?: string;
  /** Avisa o pai da blob URL pronta (ex.: botão de baixar). Recebe null ao revogar. */
  onUrl?: (url: string | null) => void;
};

// <img> não envia Authorization: busca com o token, converte em blob URL e revoga ao desmontar.
export default function AuthImage({ id, alt, className, onUrl }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const onUrlRef = useRef(onUrl);
  onUrlRef.current = onUrl;

  useEffect(() => {
    let cancelled = false;
    let created: string | null = null;
    setStatus('loading'); setUrl(null);
    fetchPhoto(id).then(blob => {
      if (cancelled) return;
      created = URL.createObjectURL(blob);
      setUrl(created); setStatus('ready'); onUrlRef.current?.(created);
    }).catch(() => { if (!cancelled) setStatus('error'); });
    return () => {
      cancelled = true;
      if (created) { URL.revokeObjectURL(created); onUrlRef.current?.(null); }
    };
  }, [id]);

  if (status === 'error') return <span className="auth-img-state error" role="img" aria-label={`Não foi possível carregar: ${alt}`}>Foto indisponível</span>;
  if (status === 'loading' || !url) return <span className="auth-img-state" role="status" aria-label="Carregando foto">Carregando…</span>;
  return <img className={className} src={url} alt={alt} draggable={false} />;
}
