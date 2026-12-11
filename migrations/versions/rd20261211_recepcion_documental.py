"""Registro administrativo independiente de recepción documental."""
from alembic import op
import sqlalchemy as sa

revision = "rd20261211"
down_revision = "uuser20261208"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("recepciones_documentales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("numero", sa.String(120), nullable=False),
        sa.Column("personal_id", sa.Integer(), sa.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("entregado_por", sa.String(221), nullable=False),
        sa.Column("coordinacion", sa.String(160), nullable=False),
        sa.Column("recibido_por", sa.String(220), nullable=False),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("fecha_hora", sa.DateTime(), nullable=False),
        sa.Column("folios", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.String(500), nullable=False),
        sa.CheckConstraint("tipo IN ('OFICIO','PROVIDENCIA')", name="ck_rd_tipo"),
        sa.CheckConstraint("folios > 0", name="ck_rd_folios"))
    for campo in ("tipo", "numero", "personal_id", "fecha_hora"):
        op.create_index("ix_recepciones_documentales_" + campo, "recepciones_documentales", [campo])

def downgrade():
    if op.get_bind().execute(sa.text("SELECT count(*) FROM recepciones_documentales")).scalar():
        raise RuntimeError("No se permite eliminar recepciones registradas.")
    op.drop_table("recepciones_documentales")
