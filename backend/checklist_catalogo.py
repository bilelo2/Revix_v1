# -*- coding: utf-8 -*-
"""Catálogo fixo do formulário IG-01 (Rev. 01) — 134 itens em 8 seções."""

ESTADOS = ('C', 'A', 'R', 'NA', 'NV')

_SECOES = [
    ('01', 'Recepção e identificação', [('Condições de entrada', [
        'Lataria, pintura e para-choques', 'Para-brisa, vidros e retrovisores',
        'Rodas e pneus (avarias aparentes)', 'Interior, estofados e acabamento',
        'Painel: alertas e luzes indicadoras', 'Chave, acessórios e objetos declarados',
        'Estepe, macaco, chave de roda e triângulo', 'Registro fotográfico de entrada'])]),
    ('02', 'Motor, injeção e ignição', [
        ('Motor e manutenção', [
            'Nível e condição aparente do óleo', 'Vazamentos de óleo / vedadores',
            'Ruídos e vibrações anormais', 'Coxins do motor',
            'Correia de acessórios / tensionadores', 'Distribuição: histórico e condição acessível',
            'Filtro de óleo (histórico de troca)', 'Filtro de ar do motor',
            'Ventilação do cárter / respiros', 'Admissão, mangueiras e conexões',
            'Turbo e intercooler, se equipado']),
        ('Injeção, alimentação e ignição', [
            'Partida a frio / quente, quando possível', 'Estabilidade da marcha lenta',
            'Falhas de combustão / funcionamento', 'Velas de ignição ou aquecimento',
            'Bobinas e cabos de vela', 'Bomba / pressão de combustível, se testada',
            'Filtro de combustível / histórico', 'Injetores e conectores',
            'Vazamentos de combustível', 'Resposta à aceleração / perda de potência',
            'Fumaça anormal no escapamento', 'Corpo de borboleta / sensores acessíveis'])]),
    ('03', 'Arrefecimento, transmissão e escapamento', [
        ('Arrefecimento', [
            'Nível e condição do líquido (motor frio)', 'Reservatório e tampa',
            'Radiador e conexões', 'Mangueiras, abraçadeiras e vazamentos',
            'Ventoinha e acionamento', 'Temperatura de funcionamento',
            'Bomba d’água (indícios / acesso)', 'Válvula termostática (indícios / teste)']),
        ('Transmissão e conjunto motriz', [
            'Nível / condição do fluido, se acessível', 'Vazamentos na transmissão',
            'Engates e trocas de marcha', 'Embreagem / atuação / patinação',
            'Coxins do câmbio', 'Semi-eixos e juntas homocinéticas',
            'Coifas e vazamentos de graxa', 'Cardã / cruzetas / suporte, se equipado',
            'Diferencial e caixa de transferência']),
        ('Escapamento e emissões', [
            'Tubulações, juntas e suportes', 'Vazamentos / ruídos no escapamento',
            'Catalisador / DPF (indícios de falha)',
            'Sondas e sensores de emissões (diagnóstico)'])]),
    ('04', 'Suspensão e direção', [
        ('Suspensão dianteira e traseira', [
            'Pivôs', 'Buchas dianteiras', 'Buchas traseiras', 'Bieletas dianteiras',
            'Bieletas traseiras', 'Amortecedores dianteiros', 'Amortecedores traseiros',
            'Coxins e rolamentos superiores dianteiros', 'Coxins dos amortecedores traseiros',
            'Bandejas dianteiras', 'Bandejas / braços traseiros', 'Molas e assentos',
            'Batentes e coifas dos amortecedores', 'Barras / braços estabilizadores e buchas',
            'Rolamentos de roda', 'Fixações e sinais de impacto / corrosão']),
        ('Direção', [
            'Terminais de direção', 'Barras axiais', 'Caixa de direção e coifas',
            'Coluna de direção / juntas', 'Folga e retorno do volante',
            'Assistência hidráulica / elétrica', 'Fluido e vazamentos da direção hidráulica'])]),
    ('05', 'Freios, pneus e rodas', [
        ('Sistema de freios', [
            'Nível / condição do fluido de freio', 'Pastilhas dianteiras', 'Pastilhas traseiras',
            'Discos dianteiros', 'Discos traseiros', 'Tambores / lonas, se equipados',
            'Pinças, cilindros e vazamentos', 'Mangueiras e tubulações',
            'Pedal, servofreio e resposta de frenagem',
            'Freio de estacionamento (curso / retenção)', 'ABS / alertas e diagnóstico']),
        ('Pneus e rodas', [
            'Desgaste irregular / sulcos', 'Cortes, bolhas e deformações', 'Pressão dos pneus',
            'Rodas: trincas, empenos e avarias', 'Fixação de rodas', 'Estepe / kit de reparo',
            'Indícios de desalinhamento / desbalanceamento'])]),
    ('06', 'Sistema elétrico, iluminação e conforto', [
        ('Elétrica e iluminação', [
            'Bateria / terminais / fixação', 'Alternador / sistema de carga', 'Motor de partida',
            'Chicotes, fusíveis e aterramentos', 'Farol baixo', 'Farol alto',
            'Luzes de posição dianteiras', 'Lanternas traseiras', 'Setas e pisca-alerta',
            'Luzes de freio / terceira luz', 'Luz de ré', 'Luz de placa', 'Farol auxiliar / milha',
            'Farol / lanterna de neblina', 'Luz de teto e cortesia', 'Buzina']),
        ('Conforto e visibilidade', [
            'Sistema de som / multimídia', 'Vidros elétricos', 'Travas elétricas', 'Alarme',
            'Ar-condicionado / ventilação', 'Limpadores e lavadores de para-brisa',
            'Retrovisores / regulagem', 'Desembaçador traseiro'])]),
    ('07', 'Segurança eletrônica e diagnóstico', [('Segurança e scanner', [
        'Cintos e fechos', 'Airbag / SRS (luz e diagnóstico)',
        'Controle de tração e estabilidade', 'Sensores de pressão dos pneus (TPMS)',
        'Alertas do painel / instrumentos', 'Comunicação com módulos disponíveis',
        'DTCs presentes / pendentes / históricos', 'Parâmetros do motor e sensores',
        'Dados congelados (freeze frame), se disponíveis',
        'Sistemas de assistência à condução, se equipados'])]),
    ('08', 'Teste de rodagem e conclusão', [('Teste de rodagem (somente em condições seguras)', [
        'Partida e funcionamento em movimento', 'Resposta do motor / aceleração',
        'Trocas de marcha / embreagem', 'Frenagem e estabilidade',
        'Direção / trajetória / vibrações', 'Ruídos de suspensão e transmissão',
        'Temperatura e alertas durante o percurso'])]),
]

CONCLUSOES = {
    'sem_anomalias': 'Sem anomalias nos itens verificados',
    'manutencao': 'Recomendações de manutenção',
    'reparo_prioritario': 'Reparo prioritário',
    'inconclusiva': 'Inspeção inconclusiva / complementar',
    'nao_circular': 'Não recomendado circular',
}


def _montar():
    numero = 0
    secoes = []
    for codigo, titulo, grupos in _SECOES:
        saida = []
        for nome, itens in grupos:
            lista = []
            for item in itens:
                numero += 1
                lista.append({'n': numero, 'nome': item})
            saida.append({'nome': nome, 'itens': lista})
        secoes.append({'codigo': codigo, 'titulo': titulo, 'grupos': saida})
    return secoes


SECOES = _montar()
TOTAL_ITENS = sum(len(g['itens']) for s in SECOES for g in s['grupos'])
assert TOTAL_ITENS == 134


def catalogo():
    return {'formulario': 'IG-01', 'revisao': '01', 'estados': list(ESTADOS),
            'conclusoes': CONCLUSOES, 'secoes': SECOES}
