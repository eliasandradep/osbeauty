"""Bloqueios de Agenda (BloqueioAgenda) não podem se sobrepor: criar ou
editar um bloqueio pros mesmos dias e horário (mesmo profissional, ou um
dos dois sendo um bloqueio geral) de outro já existente é rejeitado —
_find_bloqueio_sobreposto() em admin/routes.py, chamado em agenda_bloqueios
(criação) e agenda_bloqueio_editar (edição)."""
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


def test_criar_bloqueio_sobreposto_ao_mesmo_profissional_e_rejeitado(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof A', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()
    fim = hoje + timedelta(days=10)

    db.session.add(BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=fim,
                                   hora_inicio=time(12, 0), hora_fim=time(13, 0),
                                   motivo='Almoço', empresa_id=empresa.id))
    db.session.commit()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof.id),
        'data_inicio': hoje.isoformat(), 'data_fim': fim.isoformat(),
        'motivo': 'Reunião',
        'hora_inicio[]': ['12:30'], 'hora_fim[]': ['13:30'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'Almoço' in resp.get_data(as_text=True)  # mensagem cita o bloqueio existente
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id, motivo='Reunião').first() is None
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id).count() == 1


def test_criar_bloqueios_que_nao_se_sobrepoe_continua_permitido(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof B', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()
    fim = hoje + timedelta(days=10)

    db.session.add(BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=fim,
                                   hora_inicio=time(12, 0), hora_fim=time(13, 0),
                                   motivo='Almoço', empresa_id=empresa.id))
    db.session.commit()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof.id),
        'data_inicio': hoje.isoformat(), 'data_fim': fim.isoformat(),
        'motivo': 'Pausa da tarde',
        'hora_inicio[]': ['16:00'], 'hora_fim[]': ['16:30'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id, motivo='Pausa da tarde').first() is not None
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id).count() == 2


def test_criar_duas_janelas_sobrepostas_na_mesma_requisicao_so_aceita_uma(client):
    """As janelas de horário enviadas juntas num só POST também não podem se
    sobrepor entre si, mesmo sem nenhum bloqueio prévio no banco."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof C', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof.id),
        'data_inicio': hoje.isoformat(), 'data_fim': hoje.isoformat(),
        'motivo': 'Teste',
        'hora_inicio[]': ['09:00', '09:30'],
        'hora_fim[]':    ['10:00', '10:30'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id).count() == 1


def test_bloqueio_geral_sobreposto_a_bloqueio_de_profissional_especifico_e_rejeitado(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof D', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()

    db.session.add(BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=hoje,
                                   hora_inicio=time(9, 0), hora_fim=time(10, 0),
                                   motivo='Consulta médica', empresa_id=empresa.id))
    db.session.commit()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': '',  # geral — vale pra todo mundo
        'data_inicio': hoje.isoformat(), 'data_fim': hoje.isoformat(),
        'motivo': 'Feriado',
        'hora_inicio[]': ['09:30'], 'hora_fim[]': ['11:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'Consulta médica' in resp.get_data(as_text=True)
    assert BloqueioAgenda.query.filter_by(empresa_id=empresa.id, motivo='Feriado').first() is None


def test_bloqueios_de_profissionais_diferentes_no_mesmo_horario_nao_conflitam(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof_x = Profissional(nome='Prof X', empresa_id=empresa.id, ativo=True)
    prof_y = Profissional(nome='Prof Y', empresa_id=empresa.id, ativo=True)
    db.session.add_all([prof_x, prof_y])
    db.session.commit()
    hoje = date.today()

    db.session.add(BloqueioAgenda(profissional_id=prof_x.id, data_inicio=hoje, data_fim=hoje,
                                   hora_inicio=time(12, 0), hora_fim=time(13, 0),
                                   motivo='Almoço X', empresa_id=empresa.id))
    db.session.commit()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof_y.id),
        'data_inicio': hoje.isoformat(), 'data_fim': hoje.isoformat(),
        'motivo': 'Almoço Y',
        'hora_inicio[]': ['12:00'], 'hora_fim[]': ['13:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert BloqueioAgenda.query.filter_by(profissional_id=prof_y.id, motivo='Almoço Y').first() is not None


def test_editar_bloqueio_para_sobrepor_outro_e_rejeitado(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof E', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()

    fixo = BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=hoje,
                           hora_inicio=time(12, 0), hora_fim=time(13, 0),
                           motivo='Almoço', empresa_id=empresa.id)
    movivel = BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=hoje,
                              hora_inicio=time(16, 0), hora_fim=time(16, 30),
                              motivo='Pausa', empresa_id=empresa.id)
    db.session.add_all([fixo, movivel])
    db.session.commit()
    movivel_id = movivel.id

    resp = client.post(f'/admin/agenda/bloqueios/{movivel_id}/editar', data={
        'profissional_id': str(prof.id),
        'data_inicio': hoje.isoformat(), 'data_fim': hoje.isoformat(),
        'motivo': 'Pausa Movida',
        'hora_inicio[]': ['12:30'], 'hora_fim[]': ['13:30'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'Almoço' in resp.get_data(as_text=True)
    db.session.refresh(movivel)
    assert movivel.hora_inicio == time(16, 0)  # não foi alterado
    assert movivel.motivo == 'Pausa'


def test_editar_bloqueio_para_proprio_horario_atual_continua_funcionando(client):
    """Reenviar a edição sem mudar o horário (ou mudando só o motivo) não
    pode se autoconflitar — exclude_id na checagem de sobreposição."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof F', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    hoje = date.today()

    b = BloqueioAgenda(profissional_id=prof.id, data_inicio=hoje, data_fim=hoje,
                        hora_inicio=time(9, 0), hora_fim=time(10, 0),
                        motivo='Original', empresa_id=empresa.id)
    db.session.add(b)
    db.session.commit()
    b_id = b.id

    resp = client.post(f'/admin/agenda/bloqueios/{b_id}/editar', data={
        'profissional_id': str(prof.id),
        'data_inicio': hoje.isoformat(), 'data_fim': hoje.isoformat(),
        'motivo': 'Renomeado',
        'hora_inicio[]': ['09:00'], 'hora_fim[]': ['10:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(b)
    assert b.motivo == 'Renomeado'


def test_bloqueios_recorrentes_em_dias_da_semana_diferentes_nao_conflitam(client):
    """Segunda/Quarta e Terça/Quinta, mesmo horário — nunca caem no mesmo
    dia do calendário, então não é sobreposição de verdade."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof G', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()

    db.session.add(BloqueioAgenda(profissional_id=prof.id, data_inicio=date.today(),
                                   data_fim=date.today() + timedelta(days=3650),
                                   recorrente_diario=True, dias_semana='1,3',
                                   hora_inicio=time(8, 0), hora_fim=time(12, 0),
                                   motivo='Curso Seg/Qua', empresa_id=empresa.id))
    db.session.commit()

    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof.id),
        'recorrente_diario': 'on',
        'dias_semana[]': ['2', '4'],
        'motivo': 'Curso Ter/Qui',
        'hora_inicio[]': ['08:00'], 'hora_fim[]': ['12:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id, motivo='Curso Ter/Qui').first() is not None


def test_bloqueios_recorrentes_com_dia_da_semana_em_comum_conflitam(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof H', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()

    db.session.add(BloqueioAgenda(profissional_id=prof.id, data_inicio=date.today(),
                                   data_fim=date.today() + timedelta(days=3650),
                                   recorrente_diario=True, dias_semana='2,4',
                                   hora_inicio=time(8, 0), hora_fim=time(12, 0),
                                   motivo='Curso Ter/Qui', empresa_id=empresa.id))
    db.session.commit()

    # Segunda/Terça também inclui Terça — mesmo dia, mesmo horário.
    resp = client.post('/admin/agenda/bloqueios', data={
        'profissional_id': str(prof.id),
        'recorrente_diario': 'on',
        'dias_semana[]': ['1', '2'],
        'motivo': 'Tentativa Seg/Ter',
        'hora_inicio[]': ['09:00'], 'hora_fim[]': ['10:00'],
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'Curso Ter/Qui' in resp.get_data(as_text=True)
    assert BloqueioAgenda.query.filter_by(profissional_id=prof.id, motivo='Tentativa Seg/Ter').first() is None
