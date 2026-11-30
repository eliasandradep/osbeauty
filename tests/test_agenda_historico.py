"""Tela /admin/agenda/historico — lista de quem criou/editou/excluiu
agendamentos ou mudou status, já que qualquer perfil agora pode alterar a
agenda de qualquer profissional (ver tests/test_agenda_visualizacao_todos.py).
Só administrador enxerga essa tela (é auditoria)."""
from datetime import date, time, timedelta

from models import db, User, Profissional, Servico, Agendamento, AgendamentoHistorico
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _login_profissional(client, empresa, prof):
    user = User(name='Fulana', username=f'prof{prof.id}', email=f'prof{prof.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _setup(empresa):
    prof = Profissional(nome='Prof A', empresa_id=empresa.id, ativo=True, perfil_acesso='profissional')
    db.session.add(prof)
    db.session.flush()
    servico = Servico(nome='Corte', empresa_id=empresa.id, ativo=True)
    db.session.add(servico)
    db.session.commit()
    return prof, servico


def test_tela_de_historico_e_restrita_a_administrador(client):
    empresa = make_empresa()
    prof, servico = _setup(empresa)
    _login_profissional(client, empresa, prof)

    resp = client.get('/admin/agenda/historico')
    assert resp.status_code == 403


def test_administrador_ve_registro_apos_criar_editar_e_excluir(client):
    empresa = make_empresa()
    prof, servico = _setup(empresa)
    admin = _login_admin(client, empresa)
    dia = (date.today() + timedelta(days=1)).isoformat()

    client.post('/admin/agenda/novo', data={
        'data': dia, 'hora_inicio': '10:00', 'profissional_id': str(prof.id),
        'nome_cliente': 'Cliente X', 'servico_id': str(servico.id),
    })
    ag = Agendamento.query.filter_by(nome_cliente='Cliente X').first()
    client.post(f'/admin/agenda/{ag.id}/status', json={'status': 'confirmado'})
    client.post(f'/admin/agenda/{ag.id}/excluir')

    resp = client.get('/admin/agenda/historico')
    assert resp.status_code == 200
    body = resp.data.decode('utf-8')
    assert body.count(admin.name) >= 3
    assert 'Cliente X' in body


def test_filtro_por_acao(client):
    empresa = make_empresa()
    prof, servico = _setup(empresa)
    _login_admin(client, empresa)
    dia = (date.today() + timedelta(days=1)).isoformat()

    client.post('/admin/agenda/novo', data={
        'data': dia, 'hora_inicio': '11:00', 'profissional_id': str(prof.id),
        'nome_cliente': 'Cliente Y', 'servico_id': str(servico.id),
    })
    ag = Agendamento.query.filter_by(nome_cliente='Cliente Y').first()
    client.post(f'/admin/agenda/{ag.id}/excluir')

    badge_excluido = 'background:#e74c3c;color:#fff">Excluído</span>'

    resp = client.get('/admin/agenda/historico?acao=excluido')
    body = resp.data.decode('utf-8')
    assert badge_excluido in body

    resp2 = client.get('/admin/agenda/historico?acao=criado')
    body2 = resp2.data.decode('utf-8')
    assert 'Cliente Y' in body2
    assert badge_excluido not in body2  # a opção "Excluído" aparece no <select>, mas nenhuma linha da tabela


def test_exclusao_em_massa_na_listagem_grava_um_registro_por_agendamento(client):
    empresa = make_empresa()
    prof, servico = _setup(empresa)
    admin = _login_admin(client, empresa)
    dia = date.today() + timedelta(days=1)
    ag1 = Agendamento(empresa_id=empresa.id, profissional_id=prof.id, servico_id=servico.id,
                       nome_cliente='Em Massa 1', data=dia, hora_inicio=time(9, 0), duracao_min=30)
    ag2 = Agendamento(empresa_id=empresa.id, profissional_id=prof.id, servico_id=servico.id,
                       nome_cliente='Em Massa 2', data=dia, hora_inicio=time(9, 30), duracao_min=30)
    db.session.add_all([ag1, ag2])
    db.session.commit()
    ids = [ag1.id, ag2.id]

    resp = client.post('/admin/agenda/listagem', data={'ids': [str(i) for i in ids]}, follow_redirects=True)
    assert resp.status_code == 200
    assert Agendamento.query.filter(Agendamento.id.in_(ids)).count() == 0

    # Filtra também por empresa_id: o SQLite de teste reaproveita rowids
    # depois de exclusões (sem AUTOINCREMENT), então agendamento_id sozinho
    # pode coincidir com o de um agendamento de outro teste/empresa — algo
    # que não acontece em produção (Postgres nunca reutiliza serial).
    historicos = AgendamentoHistorico.query.filter(
        AgendamentoHistorico.agendamento_id.in_(ids),
        AgendamentoHistorico.empresa_id == empresa.id,
    ).all()
    assert len(historicos) == 2
    assert all(h.acao == 'excluido' and h.usuario_nome == admin.name for h in historicos)
