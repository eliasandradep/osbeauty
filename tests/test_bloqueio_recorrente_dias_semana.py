"""Bloqueio recorrente por dia(s) da semana (ex: Terça e Quinta das 08:00 às
12:00) — o toggle que antes só virava "Bloqueio diário" (todo santo dia,
sem fim) agora vira "Bloqueio recorrente" e exige escolher pelo menos um
dia da semana (dias_semana[] no form, coluna BloqueioAgenda.dias_semana).
Marcar os 7 dias reproduz o comportamento antigo "todo santo dia" — ver
tests/test_bloqueio_horarios_multiplos.py e
tests/test_bloqueio_sem_sobreposicao.py pros cenários de conflito."""
from datetime import date, time, timedelta

from models import db, User, Profissional, BloqueioAgenda
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_pagina_mostra_toggle_bloqueio_recorrente_e_checkboxes_de_dia(client):
    empresa = make_empresa()
    _login_admin(client, empresa)

    html = client.get('/admin/agenda/bloqueios').data.decode('utf-8')
    assert 'blModoDiarioLabel' in html
    assert 'Bloqueio por período específico' in html
    assert 'name="dias_semana[]"' in html
    assert 'Selecionar todos os dias' in html
    assert html.count('name="dias_semana[]"') == 7  # um checkbox por dia, Dom..Sáb


def test_editar_bloqueio_recorrente_troca_os_dias_da_semana(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof I', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()

    b = BloqueioAgenda(profissional_id=prof.id, data_inicio=date.today(),
                        data_fim=date.today() + timedelta(days=3650),
                        recorrente_diario=True, dias_semana='2,4',
                        hora_inicio=time(8, 0), hora_fim=time(12, 0),
                        motivo='Curso', empresa_id=empresa.id)
    db.session.add(b)
    db.session.commit()
    b_id = b.id

    resp = client.post(f'/admin/agenda/bloqueios/{b_id}/editar', data={
        'profissional_id': str(prof.id),
        'recorrente_diario': 'on',
        'dias_semana[]': ['1', '3', '5'],
        'motivo': 'Curso remarcado',
        'hora_inicio[]': ['08:00'], 'hora_fim[]': ['12:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(b)
    assert b.dias_semana == '1,3,5'
    assert b.motivo == 'Curso remarcado'


def test_editar_bloqueio_recorrente_pra_periodo_especifico_limpa_dias_semana(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof J', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()

    b = BloqueioAgenda(profissional_id=prof.id, data_inicio=date.today(),
                        data_fim=date.today() + timedelta(days=3650),
                        recorrente_diario=True, dias_semana='2,4',
                        hora_inicio=time(8, 0), hora_fim=time(12, 0),
                        motivo='Curso', empresa_id=empresa.id)
    db.session.add(b)
    db.session.commit()
    b_id = b.id

    amanha = date.today() + timedelta(days=1)
    depois = amanha + timedelta(days=5)
    resp = client.post(f'/admin/agenda/bloqueios/{b_id}/editar', data={
        'profissional_id': str(prof.id),
        'data_inicio': amanha.isoformat(), 'data_fim': depois.isoformat(),
        'motivo': 'Férias',
        'hora_inicio[]': ['08:00'], 'hora_fim[]': ['12:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(b)
    assert b.recorrente_diario is False
    assert b.dias_semana is None
    assert b.data_inicio == amanha
