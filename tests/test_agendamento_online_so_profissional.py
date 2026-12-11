"""Agendamento online deixou de ter um gate por serviço — Servico.agendamento_online
foi removido (models.py). A elegibilidade agora depende só do toggle do
profissional (Profissional.agendamento_online), já aplicado em
public/availability.py::eligible_profissionais. Cobre que um serviço
qualquer aparece em todo canal que lista "serviços agendáveis online"
(site público, atendimento por IA, funil Renata Rosa) independente de
qualquer configuração própria dele, e que só o toggle do profissional
decide quem aparece como opção dentro desse serviço."""
from flask import g

from models import db, Profissional
from public.availability import eligible_profissionais
from ai_attendance.booking import servicos_bookable
from meta_webhook.routes import _servicos_bookable
from tests.conftest import make_empresa, make_booking_setup


def test_profissional_com_toggle_ligado_fica_elegivel(app_context):
    empresa = make_empresa()
    servico, prof = make_booking_setup(empresa)
    assert prof in eligible_profissionais(servico)


def test_profissional_com_toggle_desligado_fica_de_fora(app_context):
    empresa = make_empresa()
    servico, prof = make_booking_setup(empresa)
    prof.agendamento_online = False
    db.session.commit()
    assert prof not in eligible_profissionais(servico)


def test_servico_aparece_mesmo_sem_nenhum_profissional_adicional_ligado(app_context):
    """O serviço em si nunca mais bloqueia tudo — só decide quem aparece
    dentro dele é o toggle de cada profissional vinculado."""
    empresa = make_empresa()
    servico, prof1 = make_booking_setup(empresa, nome_servico='Corte')
    prof2 = Profissional(nome='Prof Offline', empresa_id=empresa.id, ativo=True,
                          agendamento_online=False, expediente_id=prof1.expediente_id)
    db.session.add(prof2)
    servico.profissionais_adicionais.append(prof2)
    db.session.commit()

    elegiveis = eligible_profissionais(servico)
    assert prof1 in elegiveis
    assert prof2 not in elegiveis


def test_servico_listado_no_atendimento_por_ia(app_context):
    empresa = make_empresa()
    servico, _ = make_booking_setup(empresa)
    g.empresa, g.empresa_id = empresa, empresa.id
    assert servico in servicos_bookable(empresa)


def test_servico_listado_no_funil_renata_rosa(app_context):
    empresa = make_empresa()
    servico, _ = make_booking_setup(empresa)
    assert servico in _servicos_bookable(empresa.id)
