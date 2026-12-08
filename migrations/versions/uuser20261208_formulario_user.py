"""Formulario USER y ampliación no destructiva de PERSONAL UCT."""
from alembic import op
import sqlalchemy as sa

revision = "uuser20261208"
down_revision = "simpt20261103"
branch_labels = None
depends_on = None

def upgrade():
    for nombre, largo in (("cui", 13), ("puesto", 160), ("jefe_inmediato", 220), ("puesto_jefe_inmediato", 160)):
        op.add_column("personal_institucional", sa.Column(nombre, sa.String(largo), nullable=True))
    op.create_index("ix_personal_institucional_cui", "personal_institucional", ["cui"], unique=True)
    op.create_table("formularios_user",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("personal_id", sa.Integer(), sa.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("creado_por_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("ficha", sa.JSON(), nullable=False),
        sa.Column("recursos", sa.JSON(), nullable=False),
        sa.Column("compromiso", sa.JSON(), nullable=False),
        sa.Column("numero_oficio", sa.String(80)),
        sa.Column("vigencia", sa.Date()),
        sa.Column("creado_en", sa.DateTime(), nullable=False),
        sa.Column("firma_fecha", sa.Date()),
        sa.Column("firma_referencia", sa.String(180)),
        sa.Column("firma_registrada_en", sa.DateTime()),
        sa.Column("firma_registrada_por_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT")),
        sa.Column("ejecutado_en", sa.DateTime()),
        sa.Column("ejecutado_por_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="RESTRICT")),
        sa.Column("boleta_id", sa.Integer(), sa.ForeignKey("servicios_soporte_tecnico.id", ondelete="RESTRICT")),
        sa.CheckConstraint("tipo IN ('CREACION','REINICIO','INACTIVACION','RECTIFICACION')", name="ck_formulario_user_tipo"))
    for campo in ("personal_id", "tipo", "fecha", "boleta_id"):
        op.create_index("ix_formularios_user_" + campo, "formularios_user", [campo])
    op.create_table("accesos_personal_uct",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("personal_id", sa.Integer(), sa.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("recurso", sa.String(20), nullable=False),
        sa.Column("cuenta", sa.String(120), nullable=False),
        sa.Column("perfil", sa.String(120), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("ultimo_formulario_id", sa.Integer(), sa.ForeignKey("formularios_user.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vigencia", sa.Date()),
        sa.UniqueConstraint("personal_id", "recurso", name="uq_acceso_personal_recurso"),
        sa.CheckConstraint("recurso IN ('WINDOWS','EAGLE','CORREO','VPN','CAMARAS','DATACENTER')", name="ck_acceso_personal_recurso"))
    op.create_index("ix_accesos_personal_uct_personal_id", "accesos_personal_uct", ["personal_id"])

def downgrade():
    conexion = op.get_bind()
    if conexion.execute(sa.text("SELECT count(*) FROM formularios_user")).scalar() or conexion.execute(sa.text("SELECT count(*) FROM accesos_personal_uct")).scalar() or conexion.execute(sa.text("SELECT count(*) FROM personal_institucional WHERE cui IS NOT NULL OR puesto IS NOT NULL OR jefe_inmediato IS NOT NULL OR puesto_jefe_inmediato IS NOT NULL")).scalar():
        raise RuntimeError("No se permite eliminar datos de Formulario USER ni datos ampliados de PERSONAL UCT. Restaure el respaldo si corresponde.")
    op.drop_table("accesos_personal_uct")
    op.drop_table("formularios_user")
    op.drop_index("ix_personal_institucional_cui", table_name="personal_institucional")
    with op.batch_alter_table("personal_institucional") as batch:
        for nombre in ("cui", "puesto", "jefe_inmediato", "puesto_jefe_inmediato"):
            batch.drop_column(nombre)
