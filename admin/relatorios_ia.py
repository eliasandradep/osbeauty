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

from models import (db, Agendamento, AGENDAMENTO_STATUS, Profissional, Comanda, ComandaItem,
                     ContaPagar, ContaReceber)

_STATUS_VALIDOS = [s for s, _ in AGENDAMENTO_STATUS]
_STATUS_CONTA_PAGAR_VALIDOS = ('pendente', 'pago', 'cancelado')
_STATUS_CONTA_RECEBER_VALIDOS = ('pendente', 'recebido', 'cancelado')
_MAX_DIAS_PERIODO = 366
_MAX_IDAS_TOOL = 4

_PROFISSIONAL_NOME_PROP = {
    'type': 'string',
    'description': ('Opcional — nome do profissional, exatamente como aparece na lista de '
                     'profissionais ativos informada no contexto. Só informe quando o usuário '
                     'perguntar sobre UM profissional específico; sem isso, o resultado traz '
                     'o total geral com a divisão por profissional.'),
}

TOOLS = [
    {
        'name': 'contar_agendamentos',
        'description': (
            'Conta quantos agendamentos existem num período de datas, opcionalmente '
            'filtrando por status e/ou por profissional. Use pra qualquer pergunta sobre '
            'QUANTIDADE de agendamentos/horários marcados.'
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
                'profissional_nome': _PROFISSIONAL_NOME_PROP,
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
    {
        'name': 'calcular_faturamento',
        'description': (
            'Soma o faturamento GERAL (pagamentos de comandas fechadas + recebimentos de '
            'clientes) num período de datas. Use pra pergunta sobre faturamento/receita total '
            'da empresa — pra faturamento de UM profissional, use faturamento_por_profissional.'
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
    {
        'name': 'faturamento_por_profissional',
        'description': (
            'Soma o valor dos serviços/produtos vendidos em comandas fechadas, agrupado por '
            'profissional que realizou o item. Use pra "quanto cada profissional faturou" ou '
            '"quanto a [profissional] faturou".'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial, formato YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final (inclusive), formato YYYY-MM-DD.'},
                'profissional_nome': _PROFISSIONAL_NOME_PROP,
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
    {
        'name': 'calcular_comissoes',
        'description': (
            'Soma a comissão de itens de comandas fechadas, filtrando por status de pagamento '
            'da comissão e opcionalmente por profissional. Use pra "comissão a pagar/pendente" '
            '(status=pendente) ou "comissão já paga" (status=paga), geral ou de um profissional.'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial, formato YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final (inclusive), formato YYYY-MM-DD.'},
                'status': {
                    'type': 'string', 'enum': ['pendente', 'paga'],
                    'description': '"pendente" pra comissão a pagar, "paga" pra comissão já paga.',
                },
                'profissional_nome': _PROFISSIONAL_NOME_PROP,
            },
            'required': ['data_ini', 'data_fim', 'status'],
        },
    },
    {
        'name': 'calcular_contas_pagar',
        'description': (
            'Soma o valor de Contas a Pagar com vencimento num período de datas. Use pra '
            '"total de contas a pagar" — sem informar status, considera só as pendentes.'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial do vencimento, YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final do vencimento (inclusive), YYYY-MM-DD.'},
                'status': {
                    'type': 'string', 'enum': list(_STATUS_CONTA_PAGAR_VALIDOS),
                    'description': 'Opcional — sem informar, assume "pendente".',
                },
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
    {
        'name': 'calcular_contas_receber',
        'description': (
            'Soma o valor de Contas a Receber com vencimento num período de datas. Use pra '
            '"total de contas a receber" — sem informar status, considera só as pendentes.'
        ),
        'input_schema': {
            'type': 'object',
            'properties': {
                'data_ini': {'type': 'string', 'description': 'Data inicial do vencimento, YYYY-MM-DD.'},
                'data_fim': {'type': 'string', 'description': 'Data final do vencimento (inclusive), YYYY-MM-DD.'},
                'status': {
                    'type': 'string', 'enum': list(_STATUS_CONTA_RECEBER_VALIDOS),
                    'description': 'Opcional — sem informar, assume "pendente".',
                },
            },
            'required': ['data_ini', 'data_fim'],
        },
    },
]

_SYSTEM_PROMPT_BASE = (
    'Você é o assistente de relatórios do painel administrativo de um negócio de '
    'agendamentos. Seu único trabalho é responder perguntas sobre agendamentos, '
    'faturamento, comissões e contas a pagar/receber chamando as ferramentas '
    'disponíveis — NUNCA responda um número sem antes chamar a ferramenta '
    'correspondente, e NUNCA invente ou arredonde o valor que a ferramenta devolveu. '
    'Resolva datas relativas ("esse mês", "ano passado", "dezembro") contra a "Data '
    'de hoje" informada abaixo. Quando o usuário citar um profissional, use '
    '"profissional_nome" com o nome EXATAMENTE como está na lista de profissionais '
    'ativos informada abaixo — nunca invente um nome que não está na lista. Se a '
    'pergunta não for sobre nenhum desses temas, diga educadamente que ainda não sabe '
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
    nomes = [p.nome for p in
             db.session.query(Profissional).filter_by(empresa_id=empresa.id, ativo=True)
             .order_by(Profissional.nome).all()]
    linhas = [
        _SYSTEM_PROMPT_BASE,
        '',
        f'Negócio: {empresa.nome}',
        f'Data de hoje: {date.today().isoformat()}',
        '',
    ]
    if nomes:
        linhas.append('Profissionais ativos: ' + ', '.join(nomes))
    else:
        linhas.append('Nenhum profissional ativo cadastrado.')
    return '\n'.join(linhas)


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


def _resolver_profissional(empresa_id, nome):
    """Mesmo padrão de filtro livre já usado em admin/routes.py (ex.: linhas
    2524, 2624, 3592) — `ilike` parcial, só em profissionais ativos do
    tenant. Aqui o resultado alimenta um valor em R$/contagem, não uma lista
    pra revisar na tela, então qualquer ambiguidade vira erro em vez de
    adivinhar qual profissional o usuário quis dizer."""
    nome = (nome or '').strip()
    candidatos = (db.session.query(Profissional)
                  .filter(Profissional.empresa_id == empresa_id, Profissional.ativo.is_(True),
                          Profissional.nome.ilike(f'%{nome}%'))
                  .order_by(Profissional.nome).all())
    if not candidatos:
        raise ValueError(f'Nenhum profissional ativo encontrado com o nome "{nome}".')
    if len(candidatos) > 1:
        nomes = ', '.join(p.nome for p in candidatos)
        raise ValueError(f'Mais de um profissional corresponde a "{nome}": {nomes} — seja mais específico.')
    return candidatos[0]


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
    profissional_nome = (input_.get('profissional_nome') or '').strip()
    profissional = None
    if profissional_nome:
        profissional = _resolver_profissional(empresa_id, profissional_nome)
        query = query.filter(Agendamento.profissional_id == profissional.id)
    total = query.count()
    return {'tipo': 'contagem', 'total': total, 'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat(),
            'status': status or None, 'profissional': profissional.nome if profissional else None}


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
    return {'tipo': 'valor', 'total': round(total, 2),
            'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


def _itens_comanda_fechada_query(empresa_id, data_ini, data_fim):
    """Mesma base de `admin/routes.py::relatorio_comissoes` (`_base_query`) —
    só troca `tq()` (que depende de `g.empresa_id`) por um filtro explícito,
    igual ao resto deste módulo."""
    return (db.session.query(ComandaItem)
            .join(Comanda, Comanda.id == ComandaItem.comanda_id)
            .filter(
                Comanda.empresa_id == empresa_id,
                Comanda.status == 'fechada',
                Comanda.data >= data_ini, Comanda.data <= data_fim,
            ))


def faturamento_por_profissional(empresa_id, input_):
    data_ini, data_fim = _validar_periodo(input_)
    query = _itens_comanda_fechada_query(empresa_id, data_ini, data_fim)
    profissional_nome = (input_.get('profissional_nome') or '').strip()
    if profissional_nome:
        profissional = _resolver_profissional(empresa_id, profissional_nome)
        total = sum((item.valor or 0) * (item.quantidade or 1)
                     for item in query.filter(ComandaItem.profissional_id == profissional.id))
        return {'tipo': 'valor', 'profissional': profissional.nome, 'total': round(float(total), 2),
                'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}

    totais = {}
    for item in query.filter(ComandaItem.profissional_id.isnot(None)):
        totais[item.profissional_id] = totais.get(item.profissional_id, 0) + (item.valor or 0) * (item.quantidade or 1)
    nomes = {p.id: p.nome for p in db.session.query(Profissional).filter(Profissional.id.in_(totais.keys()))}
    por_profissional = sorted(
        ({'profissional': nomes.get(pid, '?'), 'total': round(float(v), 2)} for pid, v in totais.items()),
        key=lambda x: -x['total'])
    return {'tipo': 'valor', 'total_geral': round(float(sum(totais.values())), 2),
            'por_profissional': por_profissional,
            'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


def calcular_comissoes(empresa_id, input_):
    data_ini, data_fim = _validar_periodo(input_)
    status = (input_.get('status') or '').strip()
    if status not in ('pendente', 'paga'):
        raise ValueError('"status" precisa ser "pendente" ou "paga".')
    comissao_paga = (status == 'paga')

    query = _itens_comanda_fechada_query(empresa_id, data_ini, data_fim).filter(
        ComandaItem.comissao_valor.isnot(None), ComandaItem.comissao_valor != 0,
        ComandaItem.comissao_paga.is_(comissao_paga),
    )

    profissional_nome = (input_.get('profissional_nome') or '').strip()
    if profissional_nome:
        profissional = _resolver_profissional(empresa_id, profissional_nome)
        total = sum(item.comissao_calculada for item in query.filter(ComandaItem.profissional_id == profissional.id))
        return {'tipo': 'valor', 'profissional': profissional.nome, 'status': status, 'total': round(float(total), 2),
                'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}

    totais = {}
    for item in query.filter(ComandaItem.profissional_id.isnot(None)):
        totais[item.profissional_id] = totais.get(item.profissional_id, 0) + item.comissao_calculada
    nomes = {p.id: p.nome for p in db.session.query(Profissional).filter(Profissional.id.in_(totais.keys()))}
    por_profissional = sorted(
        ({'profissional': nomes.get(pid, '?'), 'total': round(float(v), 2)} for pid, v in totais.items()),
        key=lambda x: -x['total'])
    return {'tipo': 'valor', 'total_geral': round(float(sum(totais.values())), 2),
            'por_profissional': por_profissional,
            'status': status, 'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


def calcular_contas_pagar(empresa_id, input_):
    data_ini, data_fim = _validar_periodo(input_)
    status = (input_.get('status') or 'pendente').strip()
    if status not in _STATUS_CONTA_PAGAR_VALIDOS:
        raise ValueError(f'"status" inválido: "{status}" (válidos: {", ".join(_STATUS_CONTA_PAGAR_VALIDOS)}).')
    total = (db.session.query(ContaPagar)
             .filter(ContaPagar.empresa_id == empresa_id, ContaPagar.status == status,
                     ContaPagar.vencimento >= data_ini, ContaPagar.vencimento <= data_fim)
             .with_entities(ContaPagar.valor).all())
    soma = sum(v for (v,) in total)
    return {'tipo': 'valor', 'total': round(float(soma), 2), 'status': status,
            'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


def calcular_contas_receber(empresa_id, input_):
    data_ini, data_fim = _validar_periodo(input_)
    status = (input_.get('status') or 'pendente').strip()
    if status not in _STATUS_CONTA_RECEBER_VALIDOS:
        raise ValueError(f'"status" inválido: "{status}" (válidos: {", ".join(_STATUS_CONTA_RECEBER_VALIDOS)}).')
    total = (db.session.query(ContaReceber)
             .filter(ContaReceber.empresa_id == empresa_id, ContaReceber.status == status,
                     ContaReceber.vencimento >= data_ini, ContaReceber.vencimento <= data_fim)
             .with_entities(ContaReceber.valor).all())
    soma = sum(v for (v,) in total)
    return {'tipo': 'valor', 'total': round(float(soma), 2), 'status': status,
            'data_ini': data_ini.isoformat(), 'data_fim': data_fim.isoformat()}


_EXECUTORES = {
    'contar_agendamentos': contar_agendamentos,
    'calcular_faturamento': calcular_faturamento,
    'faturamento_por_profissional': faturamento_por_profissional,
    'calcular_comissoes': calcular_comissoes,
    'calcular_contas_pagar': calcular_contas_pagar,
    'calcular_contas_receber': calcular_contas_receber,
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
