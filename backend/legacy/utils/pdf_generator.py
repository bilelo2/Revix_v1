from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from config import OFICINA_NOME, OFICINA_ENDERECO, OFICINA_TELEFONE, LOGO_PATH, IMG_DIR
from utils.formatters import moeda, para_float

FONT_DIR = Path(__file__).resolve().parents[1]/'assets'/'fonts'
# Instalações sem os arquivos TTF embutidos usam as fontes padrão do ReportLab.
if (FONT_DIR/'DejaVuSans.ttf').exists() and (FONT_DIR/'DejaVuSans-Bold.ttf').exists():
    pdfmetrics.registerFont(TTFont('BGRegular', str(FONT_DIR/'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('BGBold', str(FONT_DIR/'DejaVuSans-Bold.ttf')))
    FONT_REGULAR, FONT_BOLD = 'BGRegular', 'BGBold'
else:
    FONT_REGULAR, FONT_BOLD = 'Helvetica', 'Helvetica-Bold'
WIDTH = A4[0] - 72
DARK = colors.HexColor('#172331')
RED = colors.HexColor('#B91C1C')
STYLES = getSampleStyleSheet()
STYLES['Heading1'].fontName = FONT_BOLD
STYLES['Heading2'].fontName = FONT_BOLD
STYLES.add(ParagraphStyle(name='BGBody', fontName=FONT_REGULAR, fontSize=9, leading=13, spaceAfter=5))
STYLES.add(ParagraphStyle(name='BGSmall', fontName=FONT_REGULAR, fontSize=8, leading=11))
STYLES.add(ParagraphStyle(name='BGSection', fontName=FONT_BOLD, fontSize=10, leading=14, textColor=RED, spaceBefore=10, spaceAfter=6))
STYLES.add(ParagraphStyle(name='BGHead', fontName=FONT_BOLD, fontSize=9, leading=12, textColor=colors.white))


def p(value, style='BGBody'):
    return Paragraph(escape(str(value if value is not None else '')).replace('\n','<br/>'), STYLES[style])


def table(rows, widths, header=True):
    content = [[p(cell, 'BGHead' if header and index==0 else 'BGSmall') for cell in row] for index,row in enumerate(rows)]
    result = Table(content, colWidths=widths, repeatRows=1 if header else 0, hAlign='LEFT')
    commands = [('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),
        ('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
        ('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#DDDDDD'))]
    if header:
        commands.append(('BACKGROUND',(0,0),(-1,0),DARK))
    result.setStyle(TableStyle(commands))
    return result


def header(title, subtitle):
    result = []
    if Path(LOGO_PATH).exists():
        result.append(Image(LOGO_PATH, width=52, height=52, hAlign='LEFT'))
    result += [p(OFICINA_NOME, 'Heading1'), p(f'{OFICINA_ENDERECO} | {OFICINA_TELEFONE}', 'BGSmall'),
               Spacer(1,12), p(title, 'Heading2'), p(subtitle, 'BGSmall'), Spacer(1,10)]
    return result


def finish(story):
    output = BytesIO()
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT_REGULAR,7)
        canvas.setFillColor(colors.HexColor('#666666'))
        canvas.drawString(36,22,f'BG Performance | Gerado em {datetime.now():%d/%m/%Y %H:%M}')
        canvas.drawRightString(A4[0]-36,22,f'Página {doc.page}')
        canvas.restoreState()
    SimpleDocTemplate(output, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=28, bottomMargin=40).build(story,onFirstPage=footer,onLaterPages=footer)
    output.seek(0)
    return output


def gerar_pdf_os(data):
    story = header(f"ORDEM DE SERVIÇO Nº {data.get('numero','')}", f"Data: {data.get('data','')} | Status: {data.get('status','')}")
    story += [p('CLIENTE E VEÍCULO','BGSection'),table([
        ['Cliente',data.get('cliente_nome','')],['Contato',data.get('cliente_tel','')],
        ['Endereço',f"{data.get('cliente_rua') or ''}, {data.get('cliente_num') or ''} - {data.get('cliente_bairro') or ''} | CEP {data.get('cliente_cep') or ''}"],
        ['Veículo',f"{data.get('veic_marca') or ''} {data.get('veic_modelo') or ''} | Placa {data.get('veic_placa') or ''}"],
        ['Cor / quilometragem',f"{data.get('veic_cor') or ''} / {data.get('veic_km') or ''}"],
    ],[105,WIDTH-105],header=False)]
    for label,key in [('DEFEITO RELATADO','defeito'),('DIAGNÓSTICO','diagnostico')]:
        story += [p(label,'BGSection'),p(data.get(key) or 'Não informado')]
    for label,key,amount in [('PEÇAS','pecas_lista','valor_pecas'),('SERVIÇOS','servicos_lista','valor_servicos')]:
        rows = [['Descrição','Qtd.','Unitário','Total']]
        for item in data.get(key,[]):
            rows.append([item.get('descricao',item.get('desc','')),item.get('qtd',1),
                moeda(item.get('valor_unitario',item.get('unit',0))),moeda(item.get('total',0))])
        if len(rows)==1:
            rows.append(['Sem itens detalhados', '-', '-', moeda(data.get(amount,0))])
        story += [p(label,'BGSection'),table(rows,[WIDTH-195,45,75,75])]
    story += [Spacer(1,10),table([['Total peças',moeda(data.get('valor_pecas',0))],['Total serviços',moeda(data.get('valor_servicos',0))],
        ['TOTAL DA OS',moeda(data.get('total',para_float(data.get('valor_pecas'))+para_float(data.get('valor_servicos'))))]], [WIDTH-125,125],header=False),
        p('Documento de ordem de serviço. Não substitui nota fiscal nem comprova pagamento.','BGSmall')]
    pictures=[]
    for value in data.get('fotos',[]):
        path=Path(value).resolve()
        if path.is_relative_to(Path(IMG_DIR).resolve()) and path.is_file():
            image=Image(str(path))
            image._restrictSize((WIDTH-30)/3,110)
            pictures.append(image)
    if pictures:
        story.append(p('FOTOS','BGSection'))
        for index in range(0,len(pictures),3):
            story.append(Table([pictures[index:index+3]], colWidths=[WIDTH/3]*len(pictures[index:index+3])))
            story.append(Spacer(1,8))
    story += [Spacer(1,24),table([['Assinatura do cliente: __________________','Responsável: __________________']], [WIDTH/2]*2,header=False)]
    return finish(story)


def gerar_pdf_financeiro(movimentacoes, totais, periodo_label=''):
    story=header('RELATÓRIO FINANCEIRO',periodo_label or 'Consolidado - todos os registros')
    story.append(p('Resumo gerencial dos registros. Não constitui DRE contábil. OS concluída não equivale a recebimento.'))
    rows=[['Indicador','Valor']]
    for label,key in [('Valor das OS concluídas','faturamento_os'),('Recebido em OS','recebido_os'),('A receber em OS aprovadas','a_receber'),
                      ('Outras entradas registradas','outras_entradas'),('Custos e despesas pagos','custos'),('Tributos lançados como saída','tributos'),('Saldo de caixa registrado','saldo_caixa')]:
        rows.append([label,moeda(totais[key])])
    story.append(table(rows,[WIDTH-135,135]))
    story += [Spacer(1,8),p('O saldo não inclui valores anteriores não cadastrados. Conciliar entradas antigas antes de registrar recebimentos de OS.'),
              p(f"Estimativa de ISS do parâmetro legado: {moeda(totais['iss_automatico'])}. Pendente de validação fiscal; não descontada do saldo de caixa.",'BGSmall')]
    if movimentacoes:
        story.append(p('LANÇAMENTOS MANUAIS','BGSection'))
        rows=[['Data','Tipo','Categoria / descrição','Valor']]
        for row in movimentacoes:
            rows.append([row.get('data',''),row.get('tipo',''),f"{row.get('categoria','')}\n{row.get('descricao','')}",moeda(row.get('valor',0))])
        story.append(table(rows,[64,57,WIDTH-201,80]))
    return finish(story)
