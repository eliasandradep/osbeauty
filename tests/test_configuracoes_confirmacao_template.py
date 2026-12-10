"""Tela /admin/configuracoes, section 'confirmacao_whatsapp' — campo por
tenant pra customizar o texto do Message Template de confirmação de
presença, com submissão automática à Meta (admin/routes.py::configuracoes).
Cobre: submissão inicial (cria), reenvio (edita, reusa o id salvo), ausência
de WhatsApp conectado (não chama a Meta) e falha da Meta (não altera o que
já estava salvo)."""
import json

import meta_client
from models import db, IntegracaoMeta, User
from tests.conftest import make_empresa, make_integracao_whatsapp


def _login(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    resp = client.post('/admin/login', data={'email': user.email, 'password': 'senha123'},
                        follow_redirects=True)
    assert resp.status_code == 200
    return user


def test_post_confirmacao_whatsapp_sucesso_cria_template(client, monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa, confirmacao_template_status=None)
    integ.confirmacao_template_meta_id = None
    db.session.commit()
    _login(client, empresa)

    chamadas = []
    def _fake_submeter(waba_id, template_id, nome, idioma, corpo, exemplo, access_token):
        chamadas.append((waba_id, template_id, nome, idioma, corpo, exemplo))
        return 'pendente', 'tpl-novo-123'
    monkeypatch.setattr(meta_client, 'submeter_template_whatsapp', _fake_submeter)

    texto = 'Oi {nome}! Agendamento na {empresa} dia {data} as {hora} ({servico}). Responda SIM ou NAO.'
    resp = client.post('/admin/configuracoes', data={'section': 'confirmacao_whatsapp',
                                                       'confirmacao_message': texto},
                        follow_redirects=True)
    assert resp.status_code == 200

    assert len(chamadas) == 1
    waba_id, template_id, nome, idioma, corpo, exemplo = chamadas[0]
    assert waba_id == integ.waba_id
    assert template_id is None  # primeira submissão -> cria, não edita
    assert corpo == 'Oi {{1}}! Agendamento na {{2}} dia {{3}} as {{4}} ({{5}}). Responda SIM ou NAO.'
    assert exemplo == ['Maria', empresa.nome, '15/03', '14:00', 'Corte de Cabelo']

    db.session.refresh(integ)
    assert integ.confirmacao_template_texto == texto
    assert json.loads(integ.confirmacao_template_params) == ['nome', 'empresa', 'data', 'hora', 'servico']
    assert integ.confirmacao_template_meta_id == 'tpl-novo-123'
    assert integ.confirmacao_template_status == 'pendente'
    assert integ.confirmacao_template_motivo is None


def test_post_sem_whatsapp_conectado_nao_chama_a_meta(client, monkeypatch):
    empresa = make_empresa()
    _login(client, empresa)

    chamadas = []
    monkeypatch.setattr(meta_client, 'submeter_template_whatsapp',
                         lambda *a, **kw: chamadas.append(1))

    resp = client.post('/admin/configuracoes', data={'section': 'confirmacao_whatsapp',
                                                       'confirmacao_message': 'Oi {nome}!'},
                        follow_redirects=True)
    assert resp.status_code == 200
    assert chamadas == []


def test_post_reenvio_usa_edicao_quando_ja_tem_meta_id(client, monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    integ.confirmacao_template_meta_id = 'tpl-existente-9'
    db.session.commit()
    _login(client, empresa)

    chamadas = []
    def _fake_submeter(waba_id, template_id, nome, idioma, corpo, exemplo, access_token):
        chamadas.append(template_id)
        return 'pendente', template_id
    monkeypatch.setattr(meta_client, 'submeter_template_whatsapp', _fake_submeter)

    client.post('/admin/configuracoes', data={'section': 'confirmacao_whatsapp',
                                                'confirmacao_message': 'Novo texto {nome}'},
                follow_redirects=True)

    assert chamadas == ['tpl-existente-9']
    db.session.refresh(integ)
    assert integ.confirmacao_template_meta_id == 'tpl-existente-9'
    assert integ.confirmacao_template_status == 'pendente'


def test_post_falha_na_meta_nao_altera_estado_salvo(client, monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    integ.confirmacao_template_texto = 'Texto original {nome}'
    integ.confirmacao_template_status = 'aprovado'
    db.session.commit()
    _login(client, empresa)

    def _fake_submeter(*a, **kw):
        raise RuntimeError('400 Bad Request: template rejeitado por formato')
    monkeypatch.setattr(meta_client, 'submeter_template_whatsapp', _fake_submeter)

    client.post('/admin/configuracoes', data={'section': 'confirmacao_whatsapp',
                                                'confirmacao_message': 'Texto novo {nome}'},
                follow_redirects=True)

    db.session.refresh(integ)
    assert integ.confirmacao_template_texto == 'Texto original {nome}'
    assert integ.confirmacao_template_status == 'aprovado'
