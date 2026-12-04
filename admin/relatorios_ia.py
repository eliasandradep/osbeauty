"""Assistente de Relatórios por IA (/admin/relatorios/assistente).

A IA (Claude, via Anthropic tool-use) NUNCA gera SQL nem decide um número —
ela só escolhe, a partir da pergunta em linguagem natural, qual "ferramenta"
chamar e com quais parâmetros (datas já resolvidas pra ISO, ex.: "dezembro de
2026" -> 2026-12-01..2026-12-31). O valor em si sempre vem de uma consulta
Python real, tenant-scoped pelo `empresa_id` que o código passa — nunca por
um parâmetro que a IA poderia controlar. Mesmo princípio "grounded" já usado
em ai_attendance/nlu.py e renata_rosa_bot/nlu.py.
"""
import os
from datetime import date, timedelta

from models import db, Agendamento, AGENDAMENTO_STATUS

_STATUS_VALIDOS = [s for s, _ in AGENDAMENTO_STATUS]
_MAX_DIAS_PERIODO = 366
_MAX_IDAS_TOOL = 4

TOOLS = [
    {
        'name': 'contar_agendamentos',
        'description': (
            'Conta quantos agendamentos existem num período de datas, opcionalmente '
            'filtrando por status. Use pra qualquer pergunta sobre QUANTIDADE de '
            'agendamentos/horários marcados.'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial, formato YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final (inclusive), formato YYYY-MM-DD.'},
                'status': {
                    'type': 'string',
                    'enum': _STATUS_VALIDOS,
                    'description': 'Opcional — só informe se o usuário pediu um status específico.',
                },
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
    {
        'name': 'calcular_faturamento',
        'description': (
            'Soma o faturamento (pagamentos de comandas fechadas + recebimentos de '
            'clientes) num período de datas. Use pra qualquer pergunta sobre '
            'faturamento/receita/quanto a empresa recebeu.'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial, formato YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final (inclusive), formato YYYY-MM-DD.'},
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
]

_SYSTEM_PROMPT_BASE = (
    'Você é o assistente de relatórios do painel administrativo de um negócio de '
    'agendamentos. Seu único trabalho é responder perguntas sobre agendamentos e '
    'faturamento chamando as ferramentas disponíveis — NUNCA responda um número sem '
    'antes chamar a ferramenta correspondente, e NUNCA invente ou arredonde o valor '
    'que a ferramenta devolveu. Resolva datas relativas ("esse mês", "ano passado", '
    '"dezembro") contra a "Data de hoje" informada abaixo. Se a pergunta não for '
    'sobre agendamentos ou faturamento, diga educadamente que ainda não sabe '
    'responder esse tipo de pergunta. Seja direto e curto na resposta final.'
)


class RelatorioIAError(Exception):
    """Falha ao chamar/interpretar a resposta da Claude API."""


def _client():
    import anthropic
    api_key = os.getenv('ANTHROPIC_API_KEY', '').strip()
    if not api_key:
        raise RelatorioIAError('ANTHROPIC_API_KEY não configurada.')
    timeout = float(os.getenv('AI_ATTENDANCE_TIMEOUT_SECONDS', '8'))
    return anthropic.Anthropic(api_key=api_key, timeout=timeout)


def _montar_system_prompt(empresa):
    return '\n'.join([
        _SYSTEM_PROMPT_BASE,
        '',
        f'Negócio: {empresa.nome}',
        f'Data de hoje: {date.today().isoformat()}',
    ])


def _parse_data(texto, campo):
    try:
        return date.fromisoformat((texto or '').strip())
    except ValueError:
        raise ValueError(f'"{campo}" não é uma data válida (esperado YYYY-MM-DD, veio "{texto}").')


def _validar_periodo(input_):
    data_ini = _parse_data(input_.get('data_ini'), 'data_ini')
    data_fim = _parse_data(input_.get('data_fim'), 'data_fim')
    if data_fim < data_ini:
        raise ValueError('"data_fim" não pode ser anterior a "data_ini".')
    if (data_fim - data_ini).days > _MAX_DIAS_PERIODO:
        raise ValueError(f'Período maior que {_MAX_DIAS_PERIODO} dias — peça um intervalo menor.')
    return data_ini, data_fim


def contar_agendamentos(empresa_id, input_):
    data_ini, data_fim = _validar_periodo(input_)
    query = db.session.query(Agendamento).filter(
        Agendamento.empresa_id == empresa_id,
        Agendamento.data >= data_ini, Agendamento.data <= data_fim,
    )
    status = (input_.get('status') or '').strip()
    if status:
        if status not in _STATUS_VALIDOS:
            raise ValueError(f'"status" inválido: "{status}" (válidos: {", ".join(_STATUS_VALIDOS)}).')
        query = query.filter(Agendamento.status == status)
    total = query.count()
    return {'total': total, 'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat(),
            'status': status or None}


def calcular_faturamento(empresa_id, input_):
    """`_faturamento_por_dia` lê `g.empresa_id` direto (pensado pra rodar
    dentro de uma request já tenant-scoped pelo `set_tenant_context` — ver
    admin/tenant.py). `empresa_id` aqui é o mesmo valor, só reforçando que
    esta tool nunca decide o tenant por conta própria."""
    from flask import g
    from .routes import _faturamento_por_dia  # import local — evita ciclo com admin/routes.py
    assert g.get('empresa_id') == empresa_id
    data_ini, data_fim = _validar_periodo(input_)
    fat_dias = _faturamento_por_dia(data_ini, data_fim)
    total = sum(fat_dias.values())
    return {'total': round(total, 2), 'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


_EXECUTORES = {
    'contar_agendamentos': contar_agendamentos,
    'calcular_faturamento': calcular_faturamento,
}


def _executar_tool(nome, input_, empresa_id):
    executor = _EXECUTORES.get(nome)
    if executor is None:
        return {'erro': f'ferramenta desconhecida: {nome}'}, True
    try:
        return executor(empresa_id, input_ or {}), False
    except ValueError as e:
        return {'erro': str(e)}, True


def responder_pergunta(pergunta, historico, empresa, empresa_id):
    """Loop de tool-use: chama a Claude API, executa as tools pedidas (sempre
    tenant-scoped por `empresa_id`, nunca por algo vindo da IA) e repete até
    a IA devolver um texto final. Levanta RelatorioIAError em qualquer falha
    de rede/resposta inesperada — quem chama decide a mensagem ao usuário."""
    model = os.getenv('AI_ATTENDANCE_MODEL', 'claude-sonnet-5').strip() or 'claude-sonnet-5'
    system_prompt = _montar_system_prompt(empresa)

    messages = []
    for turno in (historico or [])[-6:]:
        role = turno.get('role')
        texto = turno.get('texto')
        if role in ('user', 'assistant') and texto:
            messages.append({'role': role, 'content': texto})
    messages.append({'role': 'user', 'content': pergunta})

    ultimo_resultado = None
    cliente = _client()

    for _ in range(_MAX_IDAS_TOOL):
        try:
            resp = cliente.messages.create(
                model=model, max_tokens=512, system=system_prompt,
                messages=messages, tools=TOOLS, tool_choice={'type': 'auto'},
            )
        except Exception as e:
            raise RelatorioIAError(f'Falha na chamada à Anthropic: {e}') from e

        if resp.stop_reason != 'tool_use':
            texto_final = ''.join(
                b.text for b in resp.content if getattr(b, 'type', None) == 'text'
            ).strip()
            if not texto_final:
                raise RelatorioIAError('Resposta da Anthropic sem texto final.')
            return {'resposta': texto_final, 'ultimo_resultado': ultimo_resultado}

        messages.append({'role': 'assistant', 'content': resp.content})
        tool_results = []
        for bloco in resp.content:
            if getattr(bloco, 'type', None) != 'tool_use':
                continue
            resultado, is_error = _executar_tool(bloco.name, bloco.input, empresa_id)
            if not is_error:
                ultimo_resultado = resultado
            tool_results.append({
                'type': 'tool_result', 'tool_use_id': bloco.id,
                'content': str(resultado), 'is_error': is_error,
            })
        messages.append({'role': 'user', 'content': tool_results})

    raise RelatorioIAError('A IA não chegou a uma resposta final (muitas chamadas de ferramenta em sequência).')
