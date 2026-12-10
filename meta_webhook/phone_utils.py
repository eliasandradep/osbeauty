"""Comparação de telefones — compartilhada entre o webhook da Meta e o
atendimento por IA. Convenção já usada em todo o app: comparar só os últimos 8
dígitos, ignorando formatação/DDI (números vindos da Meta e cadastrados no
sistema raramente chegam no mesmo formato)."""
import re


def somente_digitos(texto):
    return re.sub(r'\D', '', texto or '')


def mesmo_telefone(a, b):
    """True se `a` e `b` batem nos últimos 8 dígitos (ignora formatação/DDI)."""
    da, db_ = somente_digitos(a)[-8:], somente_digitos(b)[-8:]
    if len(da) < 8 or len(db_) < 8:
        return False
    return da == db_


def para_wa_id(telefone):
    """Normaliza um telefone BR (qualquer formato salvo no cadastro) pro
    formato que a Graph API espera em `to` ao INICIAR uma conversa (dígitos
    com DDI 55) — mesma convenção já usada em JS no botão manual de
    WhatsApp da agenda e em billing/infinitepay.py. Diferente de
    mesmo_telefone/somente_digitos: aqui o DDI importa, porque é o número
    de destino de uma chamada de API, não uma comparação. None se não for
    um telefone BR plausível."""
    digitos = somente_digitos(telefone)
    if len(digitos) in (10, 11):
        digitos = '55' + digitos
    if len(digitos) < 12 or len(digitos) > 13:
        return None
    return digitos
