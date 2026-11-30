# -*- coding: utf-8 -*-
"""Consulta de CEP no servidor (Fase 3/T4, revisão BAIXO 8).

Substitui o fetch direto do navegador. Duas fontes públicas, sem chave ou
segredo. **Somente sucesso** fica no cache LRU; falhas/inexistência têm TTL
curto em memória para não transformar indisponibilidade transitória em 503
persistente. Mensagens de erro genéricas: URLs e exceções ficam só no log.
"""
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from functools import lru_cache

LOG = logging.getLogger(__name__)
FALHA_TTL = float(os.getenv('BG_CEP_FALHA_TTL', '30'))
_FALHAS = {}  # digitos -> (monotonic, estado)


class CepInvalido(ValueError):
    pass


class CepNaoEncontrado(Exception):
    pass


class FalhaCep(Exception):
    pass


class _SemCache(Exception):
    """Sinal interna: falha não deve entrar no lru_cache."""
    def __init__(self, estado):
        super().__init__(estado)
        self.estado = estado


def normalizar(valor):
    digitos = re.sub(r'\D', '', str(valor or ''))
    if not re.fullmatch(r'\d{8}', digitos):
        raise CepInvalido('Informe um CEP válido com 8 dígitos.')
    return digitos


def _contrato(digitos, payload):
    """Normaliza ViaCEP/BrasilAPI para um único formato."""
    def texto(*chaves):
        for chave in chaves:
            valor = payload.get(chave)
            if valor is not None and str(valor).strip():
                return str(valor).strip()
        return ''

    return {
        'cep': digitos,
        'logradouro': texto('logradouro', 'street'),
        'complemento': texto('complemento'),
        'bairro': texto('bairro', 'neighborhood'),
        'localidade': texto('localidade', 'city'),
        'uf': texto('uf', 'state').upper()[:2],
        'ibge': texto('ibge'),
    }


def _consultar_fontes(digitos):
    """('ok', dict) | ('nenhum', None) | ('erro', None)."""
    fontes = (
        ('viacep', 'https://viacep.com.br/ws/%s/json/' % digitos),
        ('brasilapi', 'https://brasilapi.com.br/api/cep/v2/%s' % digitos),
    )
    houve_falha = False
    for provedor, url in fontes:
        try:
            requisicao = urllib.request.Request(
                url, headers={'User-Agent': 'Revix-ERP/1.0', 'Accept': 'application/json'})
            with urllib.request.urlopen(requisicao, timeout=7) as resposta:
                conteudo = resposta.read(200_000).decode('utf-8', 'replace')
            payload = json.loads(conteudo)
            if not isinstance(payload, dict):
                raise ValueError('Formato inesperado.')
            if payload.get('erro') is True:
                continue  # ViaCEP: CEP inexistente; tenta a fonte alternativa.
            return 'ok', _contrato(digitos, payload)
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 400):
                houve_falha = True
                LOG.warning('Fonte de CEP %s falhou (HTTP %s).', provedor, exc.code)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeError) as exc:
            houve_falha = True
            LOG.warning('Fonte de CEP %s indisponível: %s', provedor, type(exc).__name__)
    return ('erro', None) if houve_falha else ('nenhum', None)


@lru_cache(maxsize=1000)
def _buscar(digitos):
    """Cache de SUCESSO. Falhas levantam _SemCache e não são guardadas aqui."""
    estado, dados = _consultar_fontes(digitos)
    if estado != 'ok':
        raise _SemCache(estado)
    return dados


def consultar(valor):
    """Devolve o contrato estável; levanta CepInvalido/CepNaoEncontrado/FalhaCep."""
    digitos = normalizar(valor)
    agora = time.monotonic()
    cached = _FALHAS.get(digitos)
    if cached and agora - cached[0] < FALHA_TTL:
        estado = cached[1]
        if estado == 'nenhum':
            raise CepNaoEncontrado('CEP não encontrado.')
        raise FalhaCep('Não foi possível consultar o CEP no momento. Tente novamente.')
    if cached:
        _FALHAS.pop(digitos, None)
    try:
        dados = _buscar(digitos)
    except _SemCache as exc:
        _FALHAS[digitos] = (agora, exc.estado)
        if exc.estado == 'nenhum':
            raise CepNaoEncontrado('CEP não encontrado.') from None
        raise FalhaCep('Não foi possível consultar o CEP no momento. Tente novamente.') from None
    return dados
