from datetime import date, datetime
from src.models import db


class User(db.Model):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)  # 'user' | 'admin' | 'motorista'
    card_balance = db.Column(db.Float, default=0.0, nullable=False)
    card_number = db.Column(db.String(25), nullable=True)
    card_holder = db.Column(db.String(100), nullable=True)
    card_type = db.Column(db.String(30), nullable=True)  # cidadao | normal | estudante | idoso | acompanhante | carteiro | colaborador | pcd
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    profile_picture = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    

    transactions = db.relationship('Transaction', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    ratings = db.relationship('Rating', backref='user', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<User {self.username}>'

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'card_balance': self.card_balance,
            'email_verified': self.email_verified,
            'profile_picture': self.profile_picture,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class Transaction(db.Model):
    __tablename__ = 'transaction'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    transaction_type = db.Column(db.String(20), nullable=False)  # 'recharge' | 'usage'
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<Transaction {self.id}: {self.transaction_type} {self.amount}>'

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'amount': self.amount,
            'transaction_type': self.transaction_type,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class BusRoute(db.Model):
    __tablename__ = 'bus_route'

    id = db.Column(db.Integer, primary_key=True)
    route_number = db.Column(db.String(20), nullable=False)
    route_name = db.Column(db.String(100), nullable=False)
    origin = db.Column(db.String(100), nullable=False)
    destination = db.Column(db.String(100), nullable=False)
    fare = db.Column(db.Float, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)

    bus_locations = db.relationship('BusLocation', backref='bus_route', lazy='dynamic')

    def __repr__(self):
        return f'<BusRoute {self.route_number}: {self.route_name}>'

    def to_dict(self):
        return {
            'id': self.id,
            'route_number': self.route_number,
            'route_name': self.route_name,
            'origin': self.origin,
            'destination': self.destination,
            'fare': self.fare,
            'active': self.active,
        }


class BusLocation(db.Model):
    __tablename__ = 'bus_location'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=True)
    bus_number = db.Column(db.String(20), nullable=True)
    bus_id = db.Column(db.Integer, unique=True, nullable=True, index=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    speed = db.Column(db.Float, default=0.0, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<BusLocation {self.bus_number or self.bus_id}: {self.latitude}, {self.longitude}>'

    def to_dict(self):
        result = {
            'id': self.id,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'speed': self.speed,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
        }
        if self.bus_id is not None:
            result['bus_id'] = self.bus_id
        if self.route_id is not None:
            result['route_id'] = self.route_id
        if self.bus_number:
            result['bus_number'] = self.bus_number
        if self.last_updated:
            result['last_updated'] = self.last_updated.isoformat()
        if self.bus_route:
            result['route'] = self.bus_route.to_dict()
        return result


class Notification(db.Model):
    __tablename__ = 'notification'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<Notification {self.id}: {self.title}>'

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'title': self.title,
            'message': self.message,
            'read': self.read,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


CNH_CATEGORIAS = ('A', 'B', 'C', 'D', 'E', 'AB', 'AC', 'AD', 'AE')


class Motorista(db.Model):
    """Motorista (RF23). O acesso ao app é feito pelo User vinculado (role='motorista')."""
    __tablename__ = 'motoristas'

    id            = db.Column(db.Integer, primary_key=True)
    usuario_id    = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    nome          = db.Column(db.String(100), nullable=False)
    cpf           = db.Column(db.String(11), unique=True, nullable=False)    # só dígitos
    cnh_numero    = db.Column(db.String(20), unique=True, nullable=False)
    cnh_categoria = db.Column(db.String(2), nullable=True)   # nulo só em registros migrados
    cnh_validade  = db.Column(db.Date, nullable=True)        # nulo só em registros migrados
    telefone      = db.Column(db.String(20), nullable=True)
    status        = db.Column(db.String(10), default='ativo', nullable=False)  # ativo | afastado | inativo
    criado_em     = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Campos herdados da versão web (linha fixa, código interno e jornada)
    bus_line       = db.Column(db.String(100), nullable=True)
    code           = db.Column(db.String(50), unique=True, nullable=True)
    first_schedule = db.Column(db.String(5), nullable=True)   # "06:00"
    last_schedule  = db.Column(db.String(5), nullable=True)   # "18:30"

    VALID_STATUSES = ('ativo', 'afastado', 'inativo')

    usuario  = db.relationship('User', backref=db.backref('motorista', uselist=False))
    vehicles = db.relationship('Vehicle', backref='driver', lazy='dynamic')

    def __repr__(self):
        return f'<Motorista {self.nome}>'

    @property
    def cnh_vencida(self) -> bool:
        return self.cnh_validade is not None and self.cnh_validade < date.today()

    def to_dict(self):
        return {
            'id': self.id,
            'usuario_id': self.usuario_id,
            'nome': self.nome,
            'email': self.usuario.email if self.usuario else None,
            'cpf': self.cpf,
            'cnh_numero': self.cnh_numero,
            'cnh_categoria': self.cnh_categoria,
            'cnh_validade': self.cnh_validade.isoformat() if self.cnh_validade else None,
            'cnh_vencida': self.cnh_vencida,
            'telefone': self.telefone,
            'status': self.status,
            'criado_em': self.criado_em.isoformat() if self.criado_em else None,
            'atualizado_em': self.atualizado_em.isoformat() if self.atualizado_em else None,
            'bus_line': self.bus_line,
            'code': self.code,
            'first_schedule': self.first_schedule,
            'last_schedule': self.last_schedule,
            # aliases usados pelas telas web legadas
            'name': self.nome,
            'cnh': self.cnh_numero,
            'created_at': self.criado_em.isoformat() if self.criado_em else None,
        }


class Rating(db.Model):
    __tablename__ = 'rating'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    overall_rating = db.Column(db.Integer, nullable=False)
    punctuality_rating = db.Column(db.Integer, default=0, nullable=False)
    cleanliness_rating = db.Column(db.Integer, default=0, nullable=False)
    comfort_rating = db.Column(db.Integer, default=0, nullable=False)
    service_rating = db.Column(db.Integer, default=0, nullable=False)
    comments = db.Column(db.Text)
    bus_line = db.Column(db.String(100))
    trip_date = db.Column(db.Date)
    trip_time = db.Column(db.Time)
    schedule_departure = db.Column(db.String(5), nullable=True)   # "07:30" — horário exato do BusSchedule
    driver_id = db.Column(db.Integer, db.ForeignKey('motoristas.id', ondelete='SET NULL'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    driver = db.relationship('Motorista', backref=db.backref('ratings', lazy='dynamic'))

    def __repr__(self):
        return f'<Rating {self.id}: {self.overall_rating}★ user={self.user_id}>'

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'overall_rating': self.overall_rating,
            'punctuality_rating': self.punctuality_rating,
            'cleanliness_rating': self.cleanliness_rating,
            'comfort_rating': self.comfort_rating,
            'service_rating': self.service_rating,
            'comments': self.comments,
            'bus_line': self.bus_line,
            'trip_date': self.trip_date.isoformat() if self.trip_date else None,
            'trip_time': self.trip_time.isoformat() if self.trip_time else None,
            'schedule_departure': self.schedule_departure,
            'driver_id': self.driver_id,
            'driver_name': self.driver.nome if self.driver else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class Vehicle(db.Model):
    __tablename__ = 'vehicle'

    id = db.Column(db.Integer, primary_key=True)
    plate = db.Column(db.String(10), unique=True, nullable=False, index=True)
    model = db.Column(db.String(50), nullable=False)
    brand = db.Column(db.String(50), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='ativo', nullable=False)  # 'ativo' | 'inativo' | 'manutencao'
    bus_line = db.Column(db.String(100))
    driver_id = db.Column(db.Integer, db.ForeignKey('motoristas.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    VALID_STATUSES = ('ativo', 'inativo', 'manutencao')

    def __repr__(self):
        return f'<Vehicle {self.plate} - {self.model}>'

    def to_dict(self):
        return {
            'id': self.id,
            'plate': self.plate,
            'model': self.model,
            'brand': self.brand,
            'year': self.year,
            'capacity': self.capacity,
            'status': self.status,
            'bus_line': self.bus_line,
            'driver_id': self.driver_id,
            'driver_name': self.driver.nome if self.driver else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class DriverTrip(db.Model):
    """Trajeto registrado pela tela web legada (motorista.html). O app usa Viagem."""
    __tablename__ = 'driver_trip'

    id             = db.Column(db.Integer, primary_key=True)
    driver_id      = db.Column(db.Integer, db.ForeignKey('motoristas.id', ondelete='CASCADE'), nullable=False)
    bus_line       = db.Column(db.String(100), nullable=False)   # "4 - Centro - Engenho Braun"
    departure_time = db.Column(db.String(5),   nullable=False)   # "09:00"
    trip_date      = db.Column(db.Date,        nullable=False)   # data em que o trajeto foi iniciado
    bus_number     = db.Column(db.String(20),  nullable=True)
    started_at     = db.Column(db.DateTime,    default=datetime.utcnow, nullable=False)
    ended_at       = db.Column(db.DateTime,    nullable=True)
    # lotação informada pelo motorista (vazio | cheio | lotado) e quando
    lotacao        = db.Column(db.String(10),  nullable=True)
    lotacao_em     = db.Column(db.DateTime,    nullable=True)

    LOTACOES = ('vazio', 'cheio', 'lotado')

    driver = db.relationship('Motorista', backref=db.backref('trips', lazy='dynamic'))

    def to_dict(self):
        return {
            'id':             self.id,
            'driver_id':      self.driver_id,
            'driver_name':    self.driver.nome if self.driver else None,
            'bus_line':       self.bus_line,
            'departure_time': self.departure_time,
            'trip_date':      self.trip_date.isoformat() if self.trip_date else None,
            'bus_number':     self.bus_number,
            'started_at':     self.started_at.isoformat() if self.started_at else None,
            'ended_at':       self.ended_at.isoformat() if self.ended_at else None,
            'lotacao':        self.lotacao,
            'lotacao_em':     self.lotacao_em.isoformat() if self.lotacao_em else None,
        }


class PasswordResetToken(db.Model):
    """Token de redefinição de senha com expiração."""
    __tablename__ = 'password_reset_token'

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    token      = db.Column(db.String(100), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used       = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    user = db.relationship('User', backref=db.backref('reset_tokens', lazy='dynamic'))

    def is_valid(self):
        return not self.used and self.expires_at > datetime.utcnow()


class DriverIncident(db.Model):
    """Ocorrência registrada pelo motorista durante o trajeto."""
    __tablename__ = 'driver_incident'

    id         = db.Column(db.Integer, primary_key=True)
    driver_id  = db.Column(db.Integer, db.ForeignKey('motoristas.id', ondelete='CASCADE'), nullable=False)
    bus_number = db.Column(db.String(20), nullable=True)
    route_id   = db.Column(db.Integer, db.ForeignKey('bus_route.id'), nullable=True)
    type       = db.Column(db.String(30), nullable=False)  # 'atraso' | 'pane' | 'acidente' | 'outro'
    description = db.Column(db.Text, nullable=True)
    status     = db.Column(db.String(20), default='aberto', nullable=False)  # 'aberto' | 'resolvido'
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    # foto anexada pelo app e local da ocorrência (aparece no mapa do admin)
    photo      = db.Column(db.String(255), nullable=True)
    latitude   = db.Column(db.Float, nullable=True)
    longitude  = db.Column(db.Float, nullable=True)

    driver = db.relationship('Motorista', backref=db.backref('incidents', lazy='dynamic'))

    def to_dict(self):
        return {
            'id': self.id,
            'driver_id': self.driver_id,
            'driver_name': self.driver.nome if self.driver else None,
            'bus_number': self.bus_number,
            'route_id': self.route_id,
            'type': self.type,
            'description': self.description,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'photo': self.photo,
            'latitude': self.latitude,
            'longitude': self.longitude,
        }


class EscalaMotorista(db.Model):
    """Escala do motorista: em que dia, em qual linha e em que horário ele trabalha."""
    __tablename__ = 'escala_motorista'
    __table_args__ = (
        db.UniqueConstraint('motorista_id', 'data', 'inicio', name='uq_escala_motorista_data_inicio'),
    )

    id           = db.Column(db.Integer, primary_key=True)
    motorista_id = db.Column(db.Integer, db.ForeignKey('motoristas.id', ondelete='CASCADE'), nullable=False, index=True)
    data         = db.Column(db.Date, nullable=False, index=True)
    linha        = db.Column(db.String(100), nullable=True)   # "7 - Centro - Efapi"
    inicio       = db.Column(db.String(5), nullable=False)    # "06:00"
    fim          = db.Column(db.String(5), nullable=False)    # "14:00"
    observacao   = db.Column(db.String(200), nullable=True)
    criado_em    = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    motorista = db.relationship('Motorista', backref=db.backref('escalas', lazy='dynamic', cascade='all, delete-orphan'))

    def to_dict(self):
        return {
            'id': self.id,
            'motorista_id': self.motorista_id,
            'motorista_nome': self.motorista.nome if self.motorista else None,
            'data': self.data.isoformat(),
            'linha': self.linha,
            'inicio': self.inicio,
            'fim': self.fim,
            'observacao': self.observacao,
        }


class EmbarqueQR(db.Model):
    """Embarque pago pelo QR Code do passageiro. O nonce único impede usar o mesmo QR duas vezes."""
    __tablename__ = 'embarque_qr'

    id             = db.Column(db.Integer, primary_key=True)
    nonce          = db.Column(db.String(32), unique=True, nullable=False)
    user_id        = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False, index=True)
    motorista_id   = db.Column(db.Integer, db.ForeignKey('motoristas.id', ondelete='SET NULL'), nullable=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id', ondelete='SET NULL'), nullable=True)
    linha          = db.Column(db.String(100), nullable=True)
    valor          = db.Column(db.Float, nullable=False)
    criado_em      = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class EmailVerificationToken(db.Model):
    """Token de verificação de e-mail para novos cadastros."""
    __tablename__ = 'email_verification_token'

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    token      = db.Column(db.String(100), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used       = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    user = db.relationship('User', backref=db.backref('verification_tokens', lazy='dynamic'))

    def is_valid(self):
        return not self.used and self.expires_at > datetime.utcnow()
