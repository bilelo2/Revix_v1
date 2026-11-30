import React, { useEffect, useState } from 'react';

// Portal público: este arquivo NÃO importa api.ts, não lê sessão, não envia
// Authorization e não dispara login/refresh. A rota pública é /v/:token.
type Item = { descricao: string; qtd: number; valor_unitario: number; total: number };
type Etapa = { data: string; titulo: string; descricao: string };
type PortalData = {
  tipo: 'VEICULO' | 'OS';
  placa: string;
  oficina: { nome: string; telefone: string; logo: string };
  veiculo: { marca: string; modelo: string; placa: string; cor: string; km: string };
  numero_os: string | null;
  status: string;
  status_label: string;
  data_os: string;
  linha_tempo: Etapa[];
  defeito: string;
  diagnostico: string;
  previsao: string;
  observacoes: string;
  pecas: Item[];
  servicos: Item[];
  subtotal: number;
  desconto_aplicado: number;
  total: number;
  orcamento: boolean;
  aviso_orcamento: string;
  aviso_fiscal: string;
  fotos: string[];
  whatsapp: { url: string; texto: string } | null;
  base_url: string;
};

const raiz = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const API_PUBLICA = raiz ? raiz + '/v/' : '/v/';

const CSS = `
.portal-page{--pc:#173b63;--pb:#3159cf;min-height:100vh;background:#f3f6fb;color:#1d2b40;font-family:Arial,Helvetica,sans-serif}
.portal-page *{box-sizing:border-box}.portal-page .wrap{max-width:680px;margin:0 auto;padding:14px}
.portal-page .card{background:#fff;border:1px solid #e5eaf2;border-radius:14px;padding:16px;margin:12px 0;box-shadow:0 4px 16px #1d35540c}
.portal-page header{display:flex;align-items:center;gap:12px}.portal-page .logo{width:48px;height:48px;object-fit:contain;border-radius:9px}
.portal-page h1{font-size:21px;margin:0;color:var(--pc)}.portal-page h2{font-size:16px;margin:0 0 10px;color:var(--pc)}
.portal-page h3{font-size:13px;margin:14px 0 5px;color:#465872}.portal-page p{margin:5px 0;font-size:14px;line-height:1.5;overflow-wrap:anywhere}
.portal-page .muted{color:#71809a;font-size:12px}.portal-page .pill{display:inline-block;background:#e7efff;color:#20499e;border-radius:20px;padding:5px 10px;font-size:11px;font-weight:700}
.portal-page .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;font-size:14px}
.portal-page .item{border-bottom:1px solid #edf0f6;padding:9px 0;display:flex;justify-content:space-between;gap:12px;font-size:14px}
.portal-page .item small{display:block;color:#71809a;font-size:12px}.portal-page .total{display:flex;justify-content:space-between;padding:7px 0;font-weight:700}
.portal-page .grand{font-size:21px;color:#136946;border-top:1px solid #dfe6f0;margin-top:8px;padding-top:12px}
.portal-page .aviso{background:#fff3d7;border-radius:9px;padding:11px;font-size:13px}
.portal-page .fiscal{color:#71809a;font-size:12px;text-align:center;margin:22px 0}
.portal-page .foto{width:100%;border-radius:9px;display:block;margin:8px 0}
.portal-page .wa{display:flex;align-items:center;justify-content:center;gap:8px;background:#128c7e;color:#fff;text-decoration:none;border-radius:10px;padding:12px;font-weight:700;font-size:14px}
.portal-page .linha{border-left:3px solid #d9e2f0;padding:0 0 10px 12px;margin-left:4px;font-size:13px}
.portal-page .erro{text-align:center;margin:18vh auto;max-width:420px;padding:0 20px}
.portal-page .spin{padding:40px;text-align:center;color:#71809a}
@media(min-width:640px){.portal-page .wrap{padding:24px}.portal-page h1{font-size:25px}.portal-page .card{padding:22px}}
`;

function brl(valor: number): string {
  return 'R$ ' + valor.toFixed(2).replace('.', ',');
}

function linha(item: Item, key: string) {
  return <div className="item" data-campo="valor_unitario" key={key}>
    <span>{item.descricao}<small>{item.qtd}x · unitário {brl(item.valor_unitario)}</small></span>
    <strong>{brl(item.total)}</strong>
  </div>;
}

export default function PublicPortal() {
  const [dados, setDados] = useState<PortalData | null>(null);
  const [erro, setErro] = useState('');
  const [carregando, setCarregando] = useState(true);

  useEffect(() => {
    let ativo = true;
    const caminho = window.location.pathname.replace(/^\/v\//, '').split('/')[0];
    let token = '';
    try { token = decodeURIComponent(caminho); } catch { token = caminho; }
    (async () => {
      try {
        // Sem credenciais, sem token de sessão e sem solicitação de refresh.
        const resposta = await fetch(API_PUBLICA + encodeURIComponent(token), {
          headers: { Accept: 'application/json' },
          credentials: 'omit',
          cache: 'no-store',
        });
        if (!ativo) return;
        if (resposta.status === 429) {
          setErro('Muitas tentativas. Tente novamente em alguns instantes.');
        } else if (!resposta.ok) {
          // 404 e 410 têm a mesma mensagem: não revela o motivo nem a oficina.
          setErro('Link indisponível ou expirado.');
        } else {
          setDados(await resposta.json() as PortalData);
        }
      } catch {
        if (ativo) setErro('Não foi possível carregar o portal. Verifique sua conexão.');
      } finally {
        if (ativo) setCarregando(false);
      }
    })();
    return () => { ativo = false; };
  }, []);

  return <div className="portal-page">
    <style>{CSS}</style>
    <div className="wrap">
      {carregando && <div className="spin">Carregando…</div>}
      {!carregando && erro && <div className="erro"><h1>Portal do cliente</h1><p>{erro}</p></div>}
      {!carregando && dados && <>
        <section className="card header">
          {dados.oficina.logo && <img className="logo" src={dados.oficina.logo} alt="" />}
          <div><h1>{dados.oficina.nome}</h1><div className="muted">{dados.oficina.telefone}</div></div>
        </section>
        {dados.whatsapp && <section className="card">
          <a className="wa" href={dados.whatsapp.url} target="_blank" rel="noopener noreferrer">
            Falar no WhatsApp
          </a>
        </section>}
        <section className="card">
          <h2>Veículo</h2>
          <div className="grid" data-campo="veiculo">
            <div><span className="muted">Marca</span><br />{dados.veiculo.marca || '—'}</div>
            <div><span className="muted">Modelo</span><br />{dados.veiculo.modelo || '—'}</div>
            <div><span className="muted">Placa</span><br />{dados.veiculo.placa || dados.placa || '—'}</div>
            <div><span className="muted">Cor</span><br />{dados.veiculo.cor || '—'}</div>
            <div><span className="muted">Quilômetros</span><br />{dados.veiculo.km || '—'}</div>
          </div>
          {dados.numero_os && <><h3>Ordem de serviço</h3>
            <p>Número: <strong>{dados.numero_os}</strong> · Abertura: {dados.data_os || '—'}</p>
            <span className="pill" data-campo="status">{dados.status_label}</span></>}
          {dados.linha_tempo.length > 0 && <><h3>Acompanhamento</h3>
            {dados.linha_tempo.map((etapa, i) => <div className="linha" key={i}>
              <strong>{etapa.titulo}</strong> {etapa.data}{etapa.descricao && <> · {etapa.descricao}</>}
            </div>)}</>}
          {dados.defeito && <><h3>Defeito informado</h3><p>{dados.defeito}</p></>}
          {dados.diagnostico && <><h3>Diagnóstico</h3><p>{dados.diagnostico}</p></>}
          {dados.previsao && <><h3>Previsão</h3><p>{dados.previsao}</p></>}
          {dados.observacoes && <><h3>Observações</h3><p>{dados.observacoes}</p></>}
        </section>
        {dados.pecas.length > 0 && <section className="card"><h2>Peças e insumos</h2>
          {dados.pecas.map((item, i) => linha(item, 'p' + i))}</section>}
        {dados.servicos.length > 0 && <section className="card"><h2>Serviços</h2>
          {dados.servicos.map((item, i) => linha(item, 's' + i))}</section>}
        <section className="card">
          <div className="total"><span>Subtotal</span><span>{brl(dados.subtotal)}</span></div>
          <div className="total" data-campo="desconto_aplicado">
            <span>Desconto aplicado</span><span>{brl(dados.desconto_aplicado)}</span>
          </div>
          <div className="total grand" data-campo="total">
            <span>Total</span><span>{brl(dados.total)}</span>
          </div>
        </section>
        {dados.orcamento && <div className="aviso">{dados.aviso_orcamento}</div>}
        {dados.fotos.map((uri, i) => <img className="foto" src={uri} alt="Foto do veículo" key={i} />)}
        <p className="fiscal">{dados.aviso_fiscal}</p>
      </>}
    </div>
  </div>;
}
