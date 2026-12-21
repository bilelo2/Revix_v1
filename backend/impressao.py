# -*- coding: utf-8 -*-
"""Documentos HTML imprimíveis (OS, checklist IG-01 e relatório do cliente).

Usado pelo app Android, que imprime/gera PDF pela WebView. As fotos vão
embutidas como data URL porque o documento não envia o token.
"""
import base64
import io
from html import escape
from pathlib import Path

from PIL import Image, ImageOps

import fotos_store
from checklist_catalogo import CONCLUSOES, ESTADOS, SECOES

TIPOS = ('os', 'checklist', 'relatorio')
_NOMES = {'C': 'Conforme', 'A': 'Atenção', 'R': 'Reparo prioritário',
          'NA': 'Não aplicável', 'NV': 'Não verificado'}
_CSS = '''@page{size:A4;margin:12mm}*{box-sizing:border-box}html,body{margin:0;padding:0}
body{font:11px Arial,sans-serif;color:#1c273b;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.header{display:flex;gap:12px;align-items:center;border-bottom:2px solid #c81f27;padding-bottom:8px;margin-bottom:10px}
.logo{width:74px;height:54px;object-fit:contain;background:#111d32;border-radius:6px;padding:5px}
.header strong{font-size:18px}.header p{margin:2px 0;color:#606979}.sub{color:#c81f27!important;font-weight:bold}
h2{font-size:19px;margin:6px 0 10px}h3{font-size:12px;margin:14px 0 6px;text-transform:uppercase}
table{width:100%;border-collapse:collapse;margin-bottom:8px}th{background:#111d32;color:#fff;text-align:left;padding:5px;font-size:10px}
td{padding:4px 5px;border-bottom:1px solid #e2e5e9;vertical-align:top;overflow-wrap:anywhere}tr{break-inside:avoid}
.ficha td:nth-child(odd){background:#eef2f7;font-weight:bold;width:18%}.ficha td:nth-child(even){width:32%}
.c{text-align:center;width:24px}.num{text-align:right;white-space:nowrap}.r{color:#b3161d;font-weight:bold}.a{color:#855410;font-weight:bold}
.totals{margin:6px 0 0 auto;width:240px}.totals div{display:flex;justify-content:space-between;margin:3px 0}
.grand{font-size:15px;font-weight:bold;border-top:2px solid #1c273b;padding-top:5px}
.fotos{display:grid;grid-template-columns:1fr 1fr;gap:10px}figure{margin:0;break-inside:avoid}
figure img{width:100%;height:200px;object-fit:contain;background:#f1f3f6}figcaption b{color:#c81f27;margin-right:5px}
.signs{display:flex;gap:30px;margin-top:42px;break-inside:avoid}.signs div{flex:1;border-top:1px solid #555;text-align:center;padding-top:5px}
.nota{margin-top:14px;font-size:9px;color:#6b7280}.pagina{break-before:page}'''


def _e(valor):
    return escape(str(valor if valor is not None else ''), quote=True)


def _brl(valor):
    texto = '{:,.2f}'.format(float(valor or 0))
    return 'R$ ' + texto.replace(',', 'X').replace('.', ',').replace('X', '.')


def _data(valor):
    texto = str(valor or '')
    if len(texto) >= 10 and texto[4] == '-':
        return '%s/%s/%s' % (texto[8:10], texto[5:7], texto[:4])
    return texto


def _foto_data_url(tenant_id, ident):
    caminho = fotos_store.localizar_para_servir(tenant_id, Path(str(ident)).name)
    if not caminho:
        return ''
    try:
        with Image.open(caminho) as original:
            imagem = ImageOps.exif_transpose(original).convert('RGB')
            imagem.thumbnail((900, 900))
            saida = io.BytesIO()
            imagem.save(saida, 'JPEG', quality=72)
    except OSError:
        return ''
    return 'data:image/jpeg;base64,' + base64.b64encode(saida.getvalue()).decode('ascii')


def _tabela(cabecalhos, linhas):
    return '<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        ''.join('<th>%s</th>' % _e(c) for c in cabecalhos), ''.join(linhas))


def _cabecalho(marca, os_, titulo):
    logo = str(marca.get('logo') or '')
    img = ('<img class="logo" src="%s" alt="">' % _e(logo)
           if logo.startswith(('data:image/', 'https://')) else '')
    contato = ' · '.join(x for x in (marca.get('endereco'), marca.get('telefone')) if x)
    veiculo = ' '.join(x for x in (os_.get('veic_marca'), os_.get('veic_modelo')) if x)
    return ('<div class="header">%s<div><strong>%s</strong><p>%s</p>'
            '<p class="sub">%s / %s / %s</p></div></div>') % (
        img, _e(marca.get('nome')), _e(contato), _e(titulo), _e(veiculo), _e(os_.get('veic_placa')))


def _ficha(os_, dados):
    ident = dados.get('identificacao') or {}
    veiculo = ' '.join(x for x in (os_.get('veic_marca'), os_.get('veic_modelo')) if x)
    linhas = [('Cliente', os_.get('cliente_nome'), 'Telefone', os_.get('cliente_tel')),
              ('Veículo', veiculo, 'Placa', os_.get('veic_placa')),
              ('Cor', os_.get('veic_cor'), 'Ano/modelo', ident.get('ano_modelo')),
              ('Quilometragem', os_.get('veic_km'), 'OS nº', os_.get('numero')),
              ('Motor', ident.get('motor'), 'Combustível', ident.get('combustivel')),
              ('Câmbio', ident.get('cambio'), 'Nível de combustível', ident.get('nivel_combustivel')),
              ('Técnico', dados.get('tecnico'), 'Entrada', ident.get('entrada') or _data(os_.get('data')))]
    html = '<table class="ficha">%s</table>' % ''.join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % tuple(map(_e, linha)) for linha in linhas)
    queixa = ident.get('queixa') or os_.get('defeito')
    if queixa:
        html += '<p><b>Queixa / serviço solicitado:</b> %s</p>' % _e(queixa)
    return html


def _orcamento(os_):
    html = ''
    for chave, titulo in (('pecas_lista', 'Peças'), ('servicos_lista', 'Serviços')):
        itens = os_.get(chave) or []
        if itens:
            html += _tabela((titulo, 'Qtd.', 'Unit.', 'Total'), [
                '<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
                    _e(i.get('descricao')), _e('%g' % float(i.get('qtd') or 0)),
                    _brl(i.get('valor_unitario')), _brl(i.get('total'))) for i in itens])
    if not html:
        html = '<p>Orçamento ainda sem itens.</p>'
    return html + ('<div class="totals"><div><span>Subtotal</span><b>%s</b></div>'
                   '<div><span>Desconto</span><b>− %s</b></div>'
                   '<div class="grand"><span>TOTAL</span><span>%s</span></div></div>') % (
        _brl(os_.get('subtotal')), _brl(os_.get('desconto_aplicado')), _brl(os_.get('total')))


def _fotos(tenant_id, dados):
    numero, html = 0, ''
    for tipo, titulo in (('entrada', 'Como o veículo chegou'), ('problema', 'Problemas encontrados')):
        figuras = []
        for foto in (f for f in dados.get('fotos') or [] if f.get('tipo') == tipo):
            numero += 1
            url = _foto_data_url(tenant_id, foto.get('ident'))
            figuras.append('<figure>%s<figcaption><b>FOTO %02d</b>%s</figcaption></figure>' % (
                '<img src="%s" alt="">' % url if url else '<p>Foto indisponível</p>',
                numero, _e(foto.get('legenda'))))
        if figuras:
            html += '<h3>%s</h3><div class="fotos">%s</div>' % (titulo, ''.join(figuras))
    return html


def _assinaturas(primeira):
    return '<div class="signs"><div>%s</div><div>Cliente / ciência</div></div>' % _e(primeira)


_NOTA = ('<p class="nota">Inspeção limitada aos itens e métodos registrados; não equivale a certificação '
         'de segurança nem autoriza reparos. Serviços adicionais dependem de autorização do cliente.</p>')


def _linha_item(rotulo, nome, item):
    item = item or {}
    marcas = ''.join('<td class="c %s">%s</td>' % (
        {'R': 'r', 'A': 'a'}.get(e, ''), '✔' if item.get('estado') == e else '') for e in ESTADOS)
    obs = ' · '.join(x for x in (item.get('local'), item.get('obs')) if x)
    return '<tr><td class="c">%s</td><td>%s</td>%s<td>%s</td></tr>' % (_e(rotulo), _e(nome), marcas, _e(obs))


def _textos(pares):
    return ''.join('<h3>%s</h3><p>%s</p>' % (t, _e(v)) for t, v in pares if v)


def _checklist(os_, dados):
    colunas = ('Nº', 'Item / condição a verificar') + ESTADOS + ('Observações / localização',)
    itens = dados.get('itens') or {}
    html = ('<h2>Checklist de inspeção</h2><p>C = Conforme | A = Atenção | R = Reparo prioritário | '
            'NA = Não aplicável | NV = Não verificado</p>') + _ficha(os_, dados)
    for secao in SECOES:
        html += '<h3>%s | %s</h3>' % (_e(secao['codigo']), _e(secao['titulo']))
        for grupo in secao['grupos']:
            html += _tabela(colunas, [_linha_item(i['n'], i['nome'], itens.get(str(i['n']))) for i in grupo['itens']])
    if dados.get('extras'):
        html += '<h3>Itens extras</h3>' + _tabela(
            colunas, [_linha_item('E%d' % n, x.get('nome'), x) for n, x in enumerate(dados['extras'], 1)])
    medicoes = dados.get('medicoes') or {}
    html += '<h3>Medições por roda</h3>' + _tabela(('Medição', 'DE', 'DD', 'TE', 'TD'), [
        '<tr><td>%s</td>%s</tr>' % (nome, ''.join(
            '<td>%s</td>' % _e(medicoes.get('%s_%s' % (chave, roda))) for roda in ('DE', 'DD', 'TE', 'TD')))
        for chave, nome in (('sulco', 'Sulco do pneu (mm)'), ('pressao', 'Pressão (psi)'),
                            ('pastilha', 'Pastilha (mm)'), ('disco', 'Disco (mm)'))])
    html += '<p>Bateria em repouso: %s V · Na partida: %s V · Carga: %s V</p><p>Histórico óleo / distribuição: %s</p>' % tuple(
        _e(medicoes.get(k)) for k in ('tensao_repouso', 'tensao_partida', 'tensao_carga', 'historico_oleo'))
    if dados.get('dtcs'):
        html += '<h3>Códigos de falha (DTC)</h3>' + _tabela(('Código', 'Módulo / status', 'Descrição', 'Ação'), [
            '<tr>%s</tr>' % ''.join('<td>%s</td>' % _e(d.get(k)) for k in ('codigo', 'modulo', 'descricao', 'acao'))
            for d in dados['dtcs']])
    rodagem = dados.get('rodagem') or {}
    realizado = {True: 'Realizado', False: 'Não realizado'}.get(rodagem.get('realizado'), 'Não informado')
    html += '<h3>Teste de rodagem</h3><p>%s</p>' % ' · '.join(
        [realizado] + ['%s: %s' % (r, _e(rodagem.get(k))) for k, r in (
            ('motivo', 'Motivo'), ('km_inicial', 'Km inicial'), ('km_final', 'Km final'),
            ('responsavel', 'Responsável')) if rodagem.get(k)])
    if dados.get('plano'):
        html += '<h3>Plano de intervenção</h3>' + _tabela(('Item', 'Serviço recomendado', 'Prior.', 'Prazo / km'), [
            '<tr>%s</tr>' % ''.join('<td>%s</td>' % _e(p.get(k)) for k in ('item', 'servico', 'prioridade', 'prazo'))
            for p in dados['plano']])
    return html + _textos([('Conclusão', CONCLUSOES.get(dados.get('conclusao'))),
                           ('Observações complementares', dados.get('observacoes')),
                           ('Restrições / não verificados', dados.get('restricoes')),
                           ('Medições adicionais', dados.get('medicoes_adicionais'))])


def _relatorio(os_, dados):
    itens = dados.get('itens') or {}
    achados, conformes, contagem = [], [], dict.fromkeys(ESTADOS, 0)
    pendentes = 0
    for secao in SECOES:
        nomes = []
        for item in (i for g in secao['grupos'] for i in g['itens']):
            marcado = itens.get(str(item['n'])) or {}
            estado = marcado.get('estado')
            if estado in contagem:
                contagem[estado] += 1
            else:
                pendentes += 1
            if estado == 'C':
                nomes.append(item['nome'])
            elif estado in ('A', 'R'):
                achados.append((secao['titulo'], item['nome'], marcado))
        if nomes:
            conformes.append('<tr><td><b>%s</b></td><td>%s</td></tr>' % (
                _e(secao['titulo']), '; '.join(map(_e, nomes))))
    achados += [(x.get('secao') or 'Itens extras', x.get('nome'), x)
                for x in dados.get('extras') or [] if x.get('estado') in ('A', 'R')]
    achados.sort(key=lambda a: a[2]['estado'] != 'R')
    html = '<h2>Relatório do veículo</h2>' + _ficha(os_, dados) + '<h3>Orçamento</h3>' + _orcamento(os_)
    html += '<h3>O que precisa de atenção</h3>' + (_tabela(('Sistema', 'Componente', 'Condição encontrada', 'Indicação'), [
        '<tr><td>%s</td><td>%s</td><td>%s</td><td class="%s">%s</td></tr>' % (
            _e(secao), _e(nome), _e(' · '.join(x for x in (i.get('local'), i.get('obs')) if x)),
            i['estado'].lower(), _NOMES[i['estado']]) for secao, nome, i in achados])
        if achados else '<p>Nenhum item marcado como atenção ou reparo.</p>')
    if dados.get('plano'):
        html += '<h3>Serviços recomendados</h3>' + _tabela(('Item', 'Serviço', 'Prazo / km'), [
            '<tr>%s</tr>' % ''.join('<td>%s</td>' % _e(p.get(k)) for k in ('item', 'servico', 'prazo'))
            for p in dados['plano']])
    html += ('<h3>Itens checados e conformes</h3><p>%d conformes · %d em atenção · %d para reparo · '
             '%d não aplicáveis · %d não verificados · %d sem marcação</p>') % (
        contagem['C'], contagem['A'], contagem['R'], contagem['NA'], contagem['NV'], pendentes)
    if conformes:
        html += '<table><tbody>%s</tbody></table>' % ''.join(conformes)
    return html + _textos([('Conclusão', CONCLUSOES.get(dados.get('conclusao')))])


def documento(tipo, tenant_id, os_, dados, marca):
    """HTML completo do documento ``tipo`` ('os', 'checklist' ou 'relatorio')."""
    if tipo == 'os':
        titulo = 'ORDEM DE SERVIÇO Nº %s' % os_.get('numero')
        corpo = ('<h2>Ordem de serviço %s · %s</h2>' % (_e(os_.get('numero')), _e(os_.get('status')))
                 + _ficha(os_, {}) + _textos([('Diagnóstico', os_.get('diagnostico')),
                                              ('Observações', os_.get('observacoes'))])
                 + '<h3>Peças e serviços</h3>' + _orcamento(os_)
                 + _assinaturas('Responsável pela oficina')
                 + '<p class="nota">Não substitui documento fiscal.</p>')
    else:
        titulo = 'INSPEÇÃO GERAL IG-01' if tipo == 'checklist' else 'INSPEÇÃO GERAL E ORÇAMENTO'
        corpo = _checklist(os_, dados) if tipo == 'checklist' else _relatorio(os_, dados)
        fotos = _fotos(tenant_id, dados)
        if fotos:
            corpo += '<div class="pagina"></div>' + _cabecalho(marca, os_, 'REGISTRO FOTOGRÁFICO') + fotos
        tecnico = (dados.get('tecnico') + ' · ' if dados.get('tecnico') else '') + 'Técnico responsável / data'
        corpo += _assinaturas(tecnico) + _NOTA
    return ('<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title>'
            '<style>%s</style></head><body>%s%s</body></html>') % (
        _e(titulo), _CSS, _cabecalho(marca, os_, titulo), corpo)
