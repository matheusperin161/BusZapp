"""lotação do ônibus, foto/local da ocorrência, escala do motorista e embarque por QR

Idempotente: o create_app() roda db.create_all() antes das migrações, então as
tabelas novas podem já existir; só as colunas novas em tabelas antigas dependem
desta migração.

Revision ID: c1f0a2b3d4e5
Revises: b7e4c1a9d2f3
Create Date: 2026-11-26 22:00:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'c1f0a2b3d4e5'
down_revision = 'b7e4c1a9d2f3'
branch_labels = None
depends_on = None


def _colunas(tabela):
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(tabela)}


def _tabelas():
    return set(sa.inspect(op.get_bind()).get_table_names())


def _add(tabela, coluna):
    if coluna.name not in _colunas(tabela):
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.add_column(coluna)


def upgrade():
    _add('driver_trip', sa.Column('lotacao', sa.String(length=10), nullable=True))
    _add('driver_trip', sa.Column('lotacao_em', sa.DateTime(), nullable=True))
    _add('driver_incident', sa.Column('photo', sa.String(length=255), nullable=True))
    _add('driver_incident', sa.Column('latitude', sa.Float(), nullable=True))
    _add('driver_incident', sa.Column('longitude', sa.Float(), nullable=True))

    tabelas = _tabelas()
    if 'escala_motorista' not in tabelas:
        _criar_escala()
    if 'embarque_qr' not in tabelas:
        _criar_embarque()


def _criar_escala():
    op.create_table(
        'escala_motorista',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('motorista_id', sa.Integer(), nullable=False),
        sa.Column('data', sa.Date(), nullable=False),
        sa.Column('linha', sa.String(length=100), nullable=True),
        sa.Column('inicio', sa.String(length=5), nullable=False),
        sa.Column('fim', sa.String(length=5), nullable=False),
        sa.Column('observacao', sa.String(length=200), nullable=True),
        sa.Column('criado_em', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['motorista_id'], ['motoristas.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('motorista_id', 'data', 'inicio', name='uq_escala_motorista_data_inicio'),
    )
    op.create_index('ix_escala_motorista_motorista_id', 'escala_motorista', ['motorista_id'])
    op.create_index('ix_escala_motorista_data', 'escala_motorista', ['data'])


def _criar_embarque():
    op.create_table(
        'embarque_qr',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nonce', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('motorista_id', sa.Integer(), nullable=True),
        sa.Column('transaction_id', sa.Integer(), nullable=True),
        sa.Column('linha', sa.String(length=100), nullable=True),
        sa.Column('valor', sa.Float(), nullable=False),
        sa.Column('criado_em', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['motorista_id'], ['motoristas.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['transaction_id'], ['transaction.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nonce'),
    )
    op.create_index('ix_embarque_qr_user_id', 'embarque_qr', ['user_id'])


def downgrade():
    op.drop_index('ix_embarque_qr_user_id', table_name='embarque_qr')
    op.drop_table('embarque_qr')
    op.drop_index('ix_escala_motorista_data', table_name='escala_motorista')
    op.drop_index('ix_escala_motorista_motorista_id', table_name='escala_motorista')
    op.drop_table('escala_motorista')
    with op.batch_alter_table('driver_incident', schema=None) as batch_op:
        batch_op.drop_column('longitude')
        batch_op.drop_column('latitude')
        batch_op.drop_column('photo')
    with op.batch_alter_table('driver_trip', schema=None) as batch_op:
        batch_op.drop_column('lotacao_em')
        batch_op.drop_column('lotacao')
