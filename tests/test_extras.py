"""Versão 2: lotação, foto da ocorrência, embarque por QR, escala e estatísticas."""
import io
from datetime import date, timedelta

from src.models import db
from src.models.user import Transaction, User
from tests.conftest import criar_usuario, login
from tests.test_motoristas import payload


def preparar_motorista(admin, client):
    """Cria o motorista pelo admin, entra como ele e abre um trajeto na linha 1.
    (admin e client são o mesmo cliente de teste: troca a sessão com entrar())"""
    entrar(client, 'admin@teste.com')
    driver_id = admin.post('/api/admin/drivers', json=payload()).get_json()['driver']['id']
    client.post('/api/auth/logout')
    login(client, 'joao@teste.com', 'segredo1')
    res = client.post('/api/auth/driver/trip/start',
                      json={'bus_line': '1 - Centro - Bairro', 'departure_time': '08:00', 'bus_number': '101'})
    assert res.status_code == 201
    return driver_id


def entrar(client, email, senha='senha123'):
    client.post('/api/auth/logout')
    login(client, email, senha)


def test_lotacao_informada_pelo_motorista(admin, client, linha):
    preparar_motorista(admin, client)
    assert client.post('/api/auth/driver/trip/lotacao', json={'lotacao': 'cheiissimo'}).status_code == 400
    res = client.post('/api/auth/driver/trip/lotacao', json={'lotacao': 'lotado'})
    assert res.status_code == 200
    assert res.get_json()['trip']['lotacao'] == 'lotado'


def test_lotacao_sem_trajeto(admin, client, linha):
    admin.post('/api/admin/drivers', json=payload())
    entrar(client, 'joao@teste.com', 'segredo1')
    assert client.post('/api/auth/driver/trip/lotacao', json={'lotacao': 'vazio'}).status_code == 409


def test_ocorrencia_com_local_e_foto(admin, client, linha, app, tmp_path):
    app.static_folder = str(tmp_path)
    preparar_motorista(admin, client)
    res = client.post('/api/incidents', json={'type': 'pane', 'latitude': -27.1, 'longitude': -52.6})
    assert res.status_code == 201
    inc = res.get_json()['incident']
    assert inc['latitude'] == -27.1

    res = client.post(f'/api/incidents/{inc["id"]}/photo',
                      data={'photo': (io.BytesIO(b'\xff\xd8\xff' + b'0' * 100), 'pneu.jpg')},
                      content_type='multipart/form-data')
    assert res.status_code == 200
    foto = res.get_json()['incident']['photo']
    assert foto.startswith('/uploads/ocorrencias/') and (tmp_path / foto.lstrip('/')).exists()

    res = client.post(f'/api/incidents/{inc["id"]}/photo',
                      data={'photo': (io.BytesIO(b'x'), 'virus.exe')}, content_type='multipart/form-data')
    assert res.status_code == 400

    entrar(client, 'admin@teste.com')
    lista = client.get('/api/incidents').get_json()
    assert lista[0]['photo'] == foto


def test_embarque_por_qr(admin, client, linha):
    passageiro = criar_usuario('ana@teste.com')
    passageiro.card_number = '1234'
    passageiro.card_balance = 10.0
    db.session.commit()

    entrar(client, 'ana@teste.com')
    qr = client.get('/api/card/qr').get_json()
    assert qr['validade_s'] == 180

    preparar_motorista(admin, client)
    res = client.post('/api/embarque', json={'token': qr['token']})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()['valor'] == 4.5
    assert db.session.get(User, passageiro.id).card_balance == 5.5
    assert Transaction.query.filter_by(user_id=passageiro.id, transaction_type='usage').count() == 1

    # o mesmo QR não passa duas vezes
    res = client.post('/api/embarque', json={'token': qr['token']})
    assert res.status_code == 409 and res.get_json()['motivo'] == 'usado'
    # QR adulterado
    assert client.post('/api/embarque', json={'token': qr['token'] + 'x'}).get_json()['motivo'] == 'invalido'


def test_embarque_saldo_insuficiente_e_sem_cartao(admin, client, linha):
    pobre = criar_usuario('bia@teste.com')
    entrar(client, 'bia@teste.com')
    assert client.get('/api/card/qr').status_code == 400  # sem cartão
    pobre.card_number = '999'
    pobre.card_balance = 1.0
    db.session.commit()
    token = client.get('/api/card/qr').get_json()['token']

    preparar_motorista(admin, client)
    res = client.post('/api/embarque', json={'token': token})
    assert res.status_code == 402 and res.get_json()['motivo'] == 'saldo'
    assert db.session.get(User, pobre.id).card_balance == 1.0


def test_escala_admin_e_motorista(admin, client, linha):
    driver_id = admin.post('/api/admin/drivers', json=payload()).get_json()['driver']['id']
    hoje = date.today().isoformat()
    corpo = {'motorista_id': driver_id, 'data': hoje, 'inicio': '06:00', 'fim': '14:00',
             'linha': '1 - Centro - Bairro'}
    res = admin.post('/api/admin/escalas', json=corpo)
    assert res.status_code == 201
    escala_id = res.get_json()['escala']['id']
    assert admin.post('/api/admin/escalas', json=corpo).status_code == 409
    assert admin.post('/api/admin/escalas', json={**corpo, 'inicio': '15:00', 'fim': '14:00'}).status_code == 400
    assert admin.put(f'/api/admin/escalas/{escala_id}', json={'fim': '15:00'}).get_json()['escala']['fim'] == '15:00'
    amanha = (date.today() + timedelta(days=1)).isoformat()
    admin.post('/api/admin/escalas', json={**corpo, 'data': amanha})
    assert len(admin.get('/api/admin/escalas').get_json()) == 2

    entrar(client, 'joao@teste.com', 'segredo1')
    minha = client.get('/api/auth/driver/escala').get_json()
    assert [e['data'] for e in minha] == [hoje, amanha]
    assert client.get('/api/admin/escalas').status_code == 403

    entrar(client, 'admin@teste.com')
    assert client.delete(f'/api/admin/escalas/{escala_id}').status_code == 200


def test_estatisticas(admin, client, linha):
    user = criar_usuario('ana@teste.com')
    db.session.add(Transaction(user_id=user.id, amount=20, transaction_type='recharge', description='x'))
    db.session.commit()
    preparar_motorista(admin, client)
    entrar(client, 'admin@teste.com')
    res = client.get('/api/admin/estatisticas?dias=7')
    assert res.status_code == 200
    dados = res.get_json()
    assert len(dados['recargas_por_dia']) == 7
    assert dados['recargas_por_dia'][-1]['total'] == 20
    assert dados['viagens_por_linha'] == [{'linha': '1', 'nome': 'Centro - Bairro', 'viagens': 1}]
    assert dados['resumo']['recargas_quantidade'] == 1
