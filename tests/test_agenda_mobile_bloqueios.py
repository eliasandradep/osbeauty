"""Bug relatado: na Agenda mobile, os bloqueios (BloqueioAgenda) não eram
demarcados em nenhuma das visões — agmCarregar() guardava no cache só
`data.events`, descartando `data.bloqueios` que o backend já devolvia
certinho (ver /admin/agenda/dados, admin/routes.py::agenda_dados). Resultado:
a visão Grade (equivalente mobile da grade desktop) nunca desenhava a faixa
de bloqueio, e a visão Dia/Semana (cards) nem avisava que o dia estava
bloqueado — só mostrava "Nenhum agendamento.". Corrigido guardando
`data.bloqueios` no cache e renderizando em ambas as visões (ver
agmBloqueiosDoDia, agmRenderGrade, agmRenderDias)."""
from models import db, User, Profissional
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_agenda_mobile_guarda_e_renderiza_bloqueios_na_grade(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    db.session.add(Profissional(nome='Prof A', empresa_id=empresa.id, ativo=True))
    db.session.commit()

    resp = client.get('/admin/agenda')
    body = resp.data.decode('utf-8')

    # o cache mobile precisa guardar os bloqueios devolvidos pelo backend,
    # não só os events — essa era a causa raiz do bug.
    assert 'bloqueios: data.bloqueios' in body
    assert 'bloqueios: []' in body  # reset do cache em _agmRefresh também inclui bloqueios

    # a visão Grade (timeline, 1 profissional) precisa desenhar a faixa de
    # bloqueio (.ag-bloqueio), igual à grade desktop.
    assert 'function agmRenderGrade' in body
    grade_fn = body.split('function agmRenderGrade')[1].split('function agmAbrirNovoNaGrade')[0]
    assert 'ag-bloqueio' in grade_fn
    assert 'agmBloqueiosDoDia' in grade_fn

    # a visão Dia/Semana (cards) precisa avisar quando o dia está bloqueado,
    # em vez de só dizer "Nenhum agendamento.".
    assert 'function agmRenderDias' in body
    dias_fn = body.split('function agmRenderDias')[1].split('function agmRenderGrade')[0]
    assert 'agm-card--bloqueio' in dias_fn
    assert 'agmBloqueiosDoDia' in dias_fn
