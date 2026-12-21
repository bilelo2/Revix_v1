# -*- coding: utf-8 -*-
"""Validação do corpo do checklist IG-01. Campos desconhecidos são rejeitados."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from checklist_catalogo import CONCLUSOES, TOTAL_ITENS

Estado = Literal['', 'C', 'A', 'R', 'NA', 'NV']


class _Fechado(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Item(_Fechado):
    estado: Estado = ''
    obs: str = Field(default='', max_length=500)
    local: str = Field(default='', max_length=60)


class Extra(Item):
    secao: str = Field(default='', max_length=80)
    nome: str = Field(min_length=1, max_length=200)


class Foto(_Fechado):
    ident: str = Field(min_length=3, max_length=300)
    tipo: Literal['entrada', 'problema'] = 'entrada'
    legenda: str = Field(default='', max_length=200)
    item: int | None = Field(default=None, ge=1, le=TOTAL_ITENS)


class Dtc(_Fechado):
    codigo: str = Field(default='', max_length=30)
    modulo: str = Field(default='', max_length=100)
    descricao: str = Field(default='', max_length=300)
    acao: str = Field(default='', max_length=300)


class Plano(_Fechado):
    item: str = Field(default='', max_length=200)
    servico: str = Field(default='', max_length=300)
    prioridade: Literal['', 'A', 'R'] = ''
    prazo: str = Field(default='', max_length=200)


class Rodagem(_Fechado):
    realizado: bool | None = None
    motivo: str = Field(default='', max_length=300)
    km_inicial: str = Field(default='', max_length=20)
    km_final: str = Field(default='', max_length=20)
    responsavel: str = Field(default='', max_length=120)


class Identificacao(_Fechado):
    ano_modelo: str = Field(default='', max_length=40)
    motor: str = Field(default='', max_length=60)
    combustivel: str = Field(default='', max_length=40)
    cambio: str = Field(default='', max_length=60)
    nivel_combustivel: str = Field(default='', max_length=40)
    entrada: str = Field(default='', max_length=40)
    queixa: str = Field(default='', max_length=2000)


class Dados(_Fechado):
    status: Literal['RASCUNHO', 'CONCLUIDO'] = 'RASCUNHO'
    tecnico: str = Field(default='', max_length=120)
    identificacao: Identificacao = Field(default_factory=Identificacao)
    itens: dict[str, Item] = Field(default_factory=dict)
    extras: list[Extra] = Field(default_factory=list, max_length=50)
    fotos: list[Foto] = Field(default_factory=list, max_length=40)
    medicoes: dict[str, str] = Field(default_factory=dict)
    dtcs: list[Dtc] = Field(default_factory=list, max_length=30)
    rodagem: Rodagem = Field(default_factory=Rodagem)
    plano: list[Plano] = Field(default_factory=list, max_length=100)
    conclusao: str = Field(default='', max_length=40)
    observacoes: str = Field(default='', max_length=5000)
    restricoes: str = Field(default='', max_length=5000)
    medicoes_adicionais: str = Field(default='', max_length=5000)

    @field_validator('itens')
    @classmethod
    def _numeros(cls, itens):
        for chave in itens:
            if not (chave.isdigit() and 1 <= int(chave) <= TOTAL_ITENS and str(int(chave)) == chave):
                raise ValueError('Item fora do formulário IG-01: %s' % chave[:20])
        return itens

    @field_validator('medicoes')
    @classmethod
    def _medicoes(cls, medicoes):
        validas = {'%s_%s' % (m, r) for m in ('sulco', 'pressao', 'pastilha', 'disco')
                   for r in ('DE', 'DD', 'TE', 'TD')}
        validas |= {'tensao_repouso', 'tensao_partida', 'tensao_carga', 'historico_oleo'}
        for chave, valor in medicoes.items():
            if chave not in validas or len(valor) > 100:
                raise ValueError('Medição inválida: %s' % chave[:30])
        return medicoes

    @field_validator('conclusao')
    @classmethod
    def _conclusao(cls, valor):
        if valor and valor not in CONCLUSOES:
            raise ValueError('Conclusão inválida.')
        return valor


class ChecklistCorpo(_Fechado):
    versao: int = Field(ge=0)
    dados: Dados
