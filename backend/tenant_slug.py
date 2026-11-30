# -*- coding: utf-8 -*-
"""Validação e normalização de slugs de tenant (Fase 1/T4)."""
import re
import unicodedata

from config import RESERVED_TENANT_SLUGS, TENANT_SLUG_PATTERN

SLUG_RE = re.compile(TENANT_SLUG_PATTERN)


def normalizar_slug(nome):
    """Slug sugerido a partir do nome: minúsculas, sem acentos, hífens."""
    texto = unicodedata.normalize('NFKD', str(nome or '')).encode('ascii', 'ignore').decode()
    texto = re.sub(r'[^a-zA-Z0-9]+', '-', texto).strip('-').lower()
    return texto


def validar_slug(slug):
    """Levanta ValueError para slugs inválidos, reservados ou com traversal."""
    valor = str(slug or '')
    if '../' in valor or '..' in valor or '/' in valor or '\\' in valor:
        raise ValueError('Slug inválido.')
    if valor != valor.lower() or not SLUG_RE.fullmatch(valor):
        raise ValueError('Slug inválido. Use 3 a 31 letras minúsculas, números ou hífens.')
    if valor in RESERVED_TENANT_SLUGS:
        raise ValueError('Este slug é reservado.')
    return valor


def slug_unico(base, existe):
    """Sufixo -2, -3... em colisão, respeitando o tamanho máximo do slug."""
    candidato = validar_slug(base)
    if not existe(candidato):
        return candidato
    sufixo = 2
    while True:
        limite = 31 - len('-%d' % sufixo)
        novo = '%s-%d' % (candidato[:limite].rstrip('-'), sufixo)
        validar_slug(novo)
        if not existe(novo):
            return novo
        sufixo += 1
