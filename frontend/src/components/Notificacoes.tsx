import { useCallback, useEffect, useRef, useState } from 'react';
import { Bell, CheckCheck } from 'lucide-react';
import { api, post } from '../api';

type Aviso = { id: number; tipo: string; titulo: string; texto: string; os_numero: string; criada_em: string | null; lida: boolean };

const quando = (iso: string | null) => {
  if (!iso) return '';
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (min < 1) return 'agora';
  if (min < 60) return `há ${min} min`;
  if (min < 1440) return `há ${Math.floor(min / 60)} h`;
  return new Date(iso).toLocaleDateString('pt-BR');
};

/** Sino do topo: consulta a cada minuto; clique abre a lista e leva à tela do aviso. */
export default function Notificacoes({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [itens, setItens] = useState<Aviso[]>([]);
  const [naoLidas, setNaoLidas] = useState(0);
  const [aberto, setAberto] = useState(false);
  const caixa = useRef<HTMLDivElement>(null);

  const carregar = useCallback(async () => {
    try {
      const r = await api<{ itens: Aviso[]; nao_lidas: number }>('/notificacoes');
      setItens(r.itens); setNaoLidas(r.nao_lidas);
    } catch { /* sem rede: mantém o que já tem */ }
  }, []);

  useEffect(() => {
    carregar();
    const t = setInterval(carregar, 60000);
    return () => clearInterval(t);
  }, [carregar]);

  useEffect(() => {
    if (!aberto) return;
    const fora = (e: MouseEvent) => { if (!caixa.current?.contains(e.target as Node)) setAberto(false); };
    document.addEventListener('mousedown', fora);
    return () => document.removeEventListener('mousedown', fora);
  }, [aberto]);

  const abrir = async (a: Aviso) => {
    if (!a.lida) { await post(`/notificacoes/${a.id}/lida`, {}).catch(() => {}); carregar(); }
    setAberto(false);
    onNavigate(a.tipo === 'vencimento' ? 'finance' : a.tipo === 'suporte' ? 'suporte' : 'orders');
  };
  const todas = async () => { await post('/notificacoes/lidas', {}).catch(() => {}); carregar(); };

  return <div className="notif" ref={caixa}>
    <button className="icon-button" title="Avisos" aria-label={naoLidas ? `Avisos: ${naoLidas} não lidos` : 'Avisos'}
      aria-expanded={aberto} onClick={() => { setAberto(!aberto); if (!aberto) carregar(); }}>
      <Bell size={19} />{naoLidas > 0 && <span className="notif-badge">{naoLidas > 99 ? '99+' : naoLidas}</span>}
    </button>
    {aberto && <div className="notif-painel" role="dialog" aria-label="Avisos">
      <div className="notif-topo"><strong>Avisos</strong>
        <button className="btn small" onClick={todas} disabled={!naoLidas}><CheckCheck size={14} /> Marcar todas como lidas</button></div>
      {itens.length === 0 && <div className="empty">Nenhum aviso por enquanto.</div>}
      <ul>{itens.map(a => <li key={a.id}>
        <button className={'notif-item ' + (a.lida ? '' : 'nova')} onClick={() => abrir(a)}>
          <strong>{a.titulo}</strong><span>{a.texto}</span><small>{quando(a.criada_em)}</small></button></li>)}</ul>
    </div>}
  </div>;
}
