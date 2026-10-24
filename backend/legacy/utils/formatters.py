# -*- coding: utf-8 -*-
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math


def decimal_value(value):
    if isinstance(value, str):
        value = value.strip().replace('R$', '').replace(' ', '')
        if ',' in value:
            value = value.replace('.', '').replace(',', '.')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError('Valor numérico inválido.') from None
    if not result.is_finite():
        raise ValueError('Valor numérico inválido.')
    return result


def cents(value):
    return decimal_value(value).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)


def para_float(valor, padrao=0.0):
    try:
        return float(decimal_value(valor))
    except ValueError:
        return padrao


def moeda(valor):
    return f'R$ {para_float(valor):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
