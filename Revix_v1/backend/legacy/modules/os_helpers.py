"""Normalização compatível com registros legados, sem alterar o banco."""
import ast
import copy
import json

STATUS_OPTIONS = ['ORÇAMENTO', 'APROVADO', 'EM EXECUÇÃO', 'AGUARDANDO PEÇA', 'PRONTO', 'FINALIZADA']


def normalize_status(value):
    return {'ABERTA': 'ORÇAMENTO', 'PRONTO / FINALIZADA': 'FINALIZADA'}.get(value, value or 'ORÇAMENTO')


def decode_list(value):
    if value is None or value == '':
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            try:
                value = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                raise ValueError('A lista de itens desta OS não pôde ser lida. Revise o registro antes de salvar.') from None
    if not isinstance(value, list):
        raise ValueError('Formato de lista inválido na OS. O registro precisa ser revisado.')
    return copy.deepcopy(value)


def prepare_draft(state, prefix, original):
    for field in ('pecas_lista', 'servicos_lista'):
        key = f'{prefix}_{field}'
        if key not in state:
            items = decode_list(original.get(field, []))
            if any(not isinstance(item, dict) or not {'descricao','qtd','valor_unitario','total'} <= item.keys() for item in items):
                raise ValueError('Há itens incompletos nesta OS. Revise o registro antes de salvar.')
            state[key] = items


def clear_draft(state, prefix):
    for key in list(state):
        if key.startswith(prefix + '_'):
            del state[key]
