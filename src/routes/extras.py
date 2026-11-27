"""Funcionalidades da versão 2 do app.

  Lotação      POST /api/auth/driver/trip/lotacao        motorista informa vazio | cheio | lotado
  Ocorrência   POST /api/incidents/<id>/photo            foto da ocorrência (multipart "photo")
  QR Code      GET  /api/card/qr                         QR do passageiro (vale 3 min, uso único)
               POST /api/embarque                        motorista lê o QR e cobra a passagem
  Escala       GET  /api/auth/driver/escala              escala do motorista logado
               GET/POST /api/admin/escalas               admin lista e cria
               PUT/DELETE /api/admin/escalas/<id>        admin edita e exclui
  Gráficos     GET  /api/admin/estatisticas?dias=30      recargas por dia, viagens por linha,
                                                         média das avaliações por semana
"""
import os
import secrets
from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, g, jsonify, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func

from src.models import db
from src.models.tracking import Viagem
from src.models.user import (BusRoute, DriverIncident, DriverTrip, EmbarqueQR, EscalaMotorista, Motorista,
                             Rating, Transaction, User)
from src.services.notification_service import create_notification
from src.utils.auth import admin_required, login_required, motorista_required

extras_bp = Blueprint('extras', __name__, url_prefix='/api')

QR_VALIDADE_S = 180
QR_SALT = 'buszapp-embarque-qr'
FOTO_EXTENSOES = {'png', 'jpg', 'jpeg', 'webp'}
FOTO_MAX_BYTES = 5 * 1024 * 1024
HORA_FMT = '%H:%M'


def _trajeto_aberto(motorista_id):
    """Trajeto (DriverTrip) em andamento do motorista hoje, o mais recente."""
    return (
        DriverTrip.query
        .filter_by(driver_id=motorista_id, trip_date=datetime.utcnow().date())
        .filter(DriverTrip.ended_at.is_(None))
        .order_by(DriverTrip.started_at.desc())
        .first()
    )


# ── Lotação ──────────────────────────────────────────────────────────────────

@extras_bp.route('/auth/driver/trip/lotacao', methods=['POST'])
@motorista_required
def informar_lotacao():
    lotacao = ((request.get_json() or {}).get('lotacao') or '').strip()
    if lotacao not in DriverTrip.LOTACOES:
        return jsonify({'error': f'Lotação inválida. Use: {", ".join(DriverTrip.LOTACOES)}'}), 400
    trip = _trajeto_aberto(g.motorista.id)
    if not trip:
        return jsonify({'error': 'Inicie o trajeto antes de informar a lotação'}), 409
    trip.lotacao = lotacao
    trip.lotacao_em = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': 'Lotação atualizada', 'trip': trip.to_dict()})


# ── Foto da ocorrência ───────────────────────────────────────────────────────

@extras_bp.route('/incidents/<int:incident_id>/photo', methods=['POST'])
@motorista_required
def enviar_foto_ocorrencia(incident_id):
    incident = db.session.get(DriverIncident, incident_id)
    if not incident or incident.driver_id != g.motorista.id:
        return jsonify({'error': 'Ocorrência não encontrada'}), 404
    arquivo = request.files.get('photo')
    if not arquivo or not arquivo.filename:
        return jsonify({'error': 'Nenhuma foto enviada'}), 400
    ext = arquivo.filename.rsplit('.', 1)[-1].lower() if '.' in arquivo.filename else ''
    if ext not in FOTO_EXTENSOES:
        return jsonify({'error': 'Formato não suportado. Use JPG, PNG ou WEBP'}), 400
    arquivo.seek(0, 2)
    tamanho = arquivo.tell()
    arquivo.seek(0)
    if tamanho > FOTO_MAX_BYTES:
        return jsonify({'error': 'Foto muito grande. Máximo 5 MB'}), 400

    pasta = os.path.join(current_app.static_folder, 'uploads', 'ocorrencias')
    os.makedirs(pasta, exist_ok=True)
    nome = f'ocorrencia_{incident.id}_{secrets.token_hex(4)}.{ext}'
    arquivo.save(os.path.join(pasta, nome))
    incident.photo = f'/uploads/ocorrencias/{nome}'
    db.session.commit()
    return jsonify({'message': 'Foto anexada', 'incident': incident.to_dict()})


# ── Embarque por QR Code ─────────────────────────────────────────────────────

def _serializador():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt=QR_SALT)


@extras_bp.route('/card/qr', methods=['GET'])
@login_required
def gerar_qr():
    """QR do passageiro: assinado, vale 3 minutos e só pode ser usado uma vez."""
    user = db.session.get(User, session['user_id'])
    if not user or not user.card_number:
        return jsonify({'error': 'Cadastre um cartão de transporte para embarcar com QR Code'}), 400
    token = _serializador().dumps({'u': user.id, 'n': secrets.token_hex(12)})
    expira = datetime.utcnow() + timedelta(seconds=QR_VALIDADE_S)
    return jsonify({
        'token': token,
        'expira_em': expira.isoformat(),
        'validade_s': QR_VALIDADE_S,
        'saldo': user.card_balance,
    })


@extras_bp.route('/embarque', methods=['POST'])
@motorista_required
def embarcar():
    """Motorista leu o QR: confere, desconta a tarifa da linha do trajeto e registra."""
    token = ((request.get_json() or {}).get('token') or '').strip()
    if not token:
        return jsonify({'error': 'QR Code vazio'}), 400
    try:
        dados = _serializador().loads(token, max_age=QR_VALIDADE_S)
    except SignatureExpired:
        return jsonify({'error': 'QR Code vencido. Peça para o passageiro gerar outro.', 'motivo': 'vencido'}), 400
    except BadSignature:
        return jsonify({'error': 'QR Code inválido', 'motivo': 'invalido'}), 400

    if EmbarqueQR.query.filter_by(nonce=dados['n']).first():
        return jsonify({'error': 'Este QR Code já foi usado', 'motivo': 'usado'}), 409

    trip = _trajeto_aberto(g.motorista.id)
    if not trip:
        return jsonify({'error': 'Inicie o trajeto antes de cobrar passagens'}), 409
    numero = trip.bus_line.split(' - ', 1)[0].strip()
    linha = BusRoute.query.filter_by(route_number=numero).first()
    if not linha:
        return jsonify({'error': f'Linha {numero} não encontrada'}), 404

    passageiro = db.session.get(User, dados['u'])
    if not passageiro:
        return jsonify({'error': 'Passageiro não encontrado', 'motivo': 'invalido'}), 404
    if passageiro.card_balance < linha.fare:
        return jsonify({
            'error': f'Saldo insuficiente (R$ {passageiro.card_balance:.2f})',
            'motivo': 'saldo',
            'passageiro': passageiro.username,
        }), 402

    passageiro.card_balance -= linha.fare
    tx = Transaction(
        user_id=passageiro.id,
        amount=-linha.fare,
        transaction_type='usage',
        description=f'Embarque por QR - Linha {linha.route_number}',
    )
    db.session.add(tx)
    db.session.flush()
    db.session.add(EmbarqueQR(nonce=dados['n'], user_id=passageiro.id, motorista_id=g.motorista.id,
                              transaction_id=tx.id, linha=trip.bus_line, valor=linha.fare))
    db.session.commit()

    if passageiro.card_balance < 5.0:
        create_notification(passageiro.id, 'Saldo Baixo',
                            f'Saldo atual: R$ {passageiro.card_balance:.2f}. Recarregue para evitar interrupções.')
    return jsonify({
        'message': 'Embarque liberado',
        'passageiro': passageiro.username,
        'tipo_cartao': passageiro.card_type,
        'valor': linha.fare,
        'saldo': passageiro.card_balance,
    })


# ── Escala dos motoristas ────────────────────────────────────────────────────

def _ler_escala(data, parcial=False):
    """Valida o corpo; devolve (campos, erro)."""
    campos = {}
    if not parcial or 'motorista_id' in data:
        motorista = db.session.get(Motorista, int(data.get('motorista_id') or 0))
        if not motorista:
            return None, 'Motorista não encontrado'
        campos['motorista_id'] = motorista.id
    if not parcial or 'data' in data:
        try:
            campos['data'] = date.fromisoformat(str(data.get('data')))
        except ValueError:
            return None, 'Data inválida (use AAAA-MM-DD)'
    for chave in ('inicio', 'fim'):
        if not parcial or chave in data:
            try:
                datetime.strptime(str(data.get(chave)), HORA_FMT)
            except ValueError:
                return None, f'Horário de {chave} inválido (use HH:MM)'
            campos[chave] = str(data.get(chave))
    if 'inicio' in campos and 'fim' in campos and campos['fim'] <= campos['inicio']:
        return None, 'O fim precisa ser depois do início'
    for chave in ('linha', 'observacao'):
        if chave in data:
            campos[chave] = (data.get(chave) or '').strip() or None
    return campos, None


@extras_bp.route('/admin/escalas', methods=['GET'])
@admin_required
def listar_escalas():
    """?de=AAAA-MM-DD&ate=AAAA-MM-DD&motorista_id= (padrão: hoje até 7 dias)."""
    try:
        de = date.fromisoformat(request.args.get('de') or date.today().isoformat())
        ate = date.fromisoformat(request.args.get('ate') or (de + timedelta(days=6)).isoformat())
    except ValueError:
        return jsonify({'error': 'Datas inválidas'}), 400
    q = EscalaMotorista.query.filter(EscalaMotorista.data >= de, EscalaMotorista.data <= ate)
    if request.args.get('motorista_id'):
        q = q.filter_by(motorista_id=int(request.args['motorista_id']))
    q = q.order_by(EscalaMotorista.data, EscalaMotorista.inicio)
    return jsonify([e.to_dict() for e in q.all()])


@extras_bp.route('/admin/escalas', methods=['POST'])
@admin_required
def criar_escala():
    campos, erro = _ler_escala(request.get_json() or {})
    if erro:
        return jsonify({'error': erro}), 400
    if EscalaMotorista.query.filter_by(motorista_id=campos['motorista_id'], data=campos['data'],
                                       inicio=campos['inicio']).first():
        return jsonify({'error': 'Esse motorista já tem turno nesse dia e horário'}), 409
    escala = EscalaMotorista(**campos)
    db.session.add(escala)
    db.session.commit()
    create_notification(escala.motorista.usuario_id, 'Nova escala',
                        f'{escala.data.strftime("%d/%m")}: {escala.inicio}–{escala.fim}'
                        + (f' · Linha {escala.linha}' if escala.linha else ''))
    return jsonify({'message': 'Escala criada', 'escala': escala.to_dict()}), 201


@extras_bp.route('/admin/escalas/<int:escala_id>', methods=['PUT'])
@admin_required
def editar_escala(escala_id):
    escala = db.session.get(EscalaMotorista, escala_id)
    if not escala:
        return jsonify({'error': 'Escala não encontrada'}), 404
    campos, erro = _ler_escala(request.get_json() or {}, parcial=True)
    if erro:
        return jsonify({'error': erro}), 400
    inicio, fim = campos.get('inicio', escala.inicio), campos.get('fim', escala.fim)
    if fim <= inicio:
        return jsonify({'error': 'O fim precisa ser depois do início'}), 400
    for chave, valor in campos.items():
        setattr(escala, chave, valor)
    db.session.commit()
    return jsonify({'message': 'Escala atualizada', 'escala': escala.to_dict()})


@extras_bp.route('/admin/escalas/<int:escala_id>', methods=['DELETE'])
@admin_required
def excluir_escala(escala_id):
    escala = db.session.get(EscalaMotorista, escala_id)
    if not escala:
        return jsonify({'error': 'Escala não encontrada'}), 404
    db.session.delete(escala)
    db.session.commit()
    return jsonify({'message': 'Escala excluída'})


@extras_bp.route('/auth/driver/escala', methods=['GET'])
@motorista_required
def minha_escala():
    """Escala do motorista logado: de hoje até ?dias= (padrão 7)."""
    dias = max(1, min(int(request.args.get('dias', 7)), 31))
    hoje = date.today()
    itens = (
        EscalaMotorista.query
        .filter_by(motorista_id=g.motorista.id)
        .filter(EscalaMotorista.data >= hoje, EscalaMotorista.data < hoje + timedelta(days=dias))
        .order_by(EscalaMotorista.data, EscalaMotorista.inicio)
        .all()
    )
    return jsonify([e.to_dict() for e in itens])


# ── Gráficos do painel ───────────────────────────────────────────────────────

@extras_bp.route('/admin/estatisticas', methods=['GET'])
@admin_required
def estatisticas():
    dias = max(7, min(int(request.args.get('dias', 30)), 180))
    inicio = datetime.utcnow().date() - timedelta(days=dias - 1)
    desde = datetime.combine(inicio, datetime.min.time())

    # recargas por dia (todos os dias do período, mesmo os sem recarga)
    por_dia = {inicio + timedelta(days=i): {'total': 0.0, 'quantidade': 0} for i in range(dias)}
    for tx in Transaction.query.filter(Transaction.transaction_type == 'recharge',
                                       Transaction.created_at >= desde).all():
        dia = tx.created_at.date()
        if dia in por_dia:
            por_dia[dia]['total'] += tx.amount
            por_dia[dia]['quantidade'] += 1
    recargas = [{'dia': d.isoformat(), 'total': round(v['total'], 2), 'quantidade': v['quantidade']}
                for d, v in sorted(por_dia.items())]

    # viagens por linha: trajetos do site/app (DriverTrip) + viagens do sistema novo
    viagens = {}
    for (linha, qtd) in (db.session.query(DriverTrip.bus_line, func.count(DriverTrip.id))
                         .filter(DriverTrip.trip_date >= inicio).group_by(DriverTrip.bus_line).all()):
        numero = (linha or '?').split(' - ', 1)[0].strip()
        viagens[numero] = viagens.get(numero, 0) + qtd
    for v in Viagem.query.filter(Viagem.iniciada_em >= desde).all():
        numero = (v.linha.route_name if v.linha else '?').replace('Linha_', '', 1)
        viagens[numero] = viagens.get(numero, 0) + 1
    nomes = {r.route_number: r.route_name for r in BusRoute.query.all()}
    por_linha = sorted(
        [{'linha': n, 'nome': nomes.get(n), 'viagens': q} for n, q in viagens.items()],
        key=lambda x: -x['viagens'],
    )

    # média das avaliações por semana (segunda-feira de cada semana)
    semanas = {}
    for r in Rating.query.filter(Rating.created_at >= desde).all():
        seg = r.created_at.date() - timedelta(days=r.created_at.weekday())
        semanas.setdefault(seg, []).append(r.overall_rating)
    avaliacoes = [{'semana': s.isoformat(), 'media': round(sum(n) / len(n), 2), 'quantidade': len(n)}
                  for s, n in sorted(semanas.items())]

    total_recargas = sum(r['total'] for r in recargas)
    return jsonify({
        'dias': dias,
        'recargas_por_dia': recargas,
        'viagens_por_linha': por_linha,
        'avaliacoes_por_semana': avaliacoes,
        'resumo': {
            'recargas_total': round(total_recargas, 2),
            'recargas_quantidade': sum(r['quantidade'] for r in recargas),
            'viagens': sum(x['viagens'] for x in por_linha),
            'embarques_qr': EmbarqueQR.query.filter(EmbarqueQR.criado_em >= desde).count(),
            'media_avaliacoes': round(sum(a['media'] * a['quantidade'] for a in avaliacoes)
                                      / max(1, sum(a['quantidade'] for a in avaliacoes)), 2)
            if avaliacoes else None,
        },
    })
