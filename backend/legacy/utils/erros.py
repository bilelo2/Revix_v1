# -*- coding: utf-8 -*-
"""Erros de domínio compartilhados.

``NaoEncontrado`` herda de ValueError: quem já captura ValueError continua
tratando como 422; o handler global da API a converte em 404.
"""


class NaoEncontrado(ValueError):
    """Recurso inexistente (OS, conta da agenda, usuário) no tenant da sessão."""
