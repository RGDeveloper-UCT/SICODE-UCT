"""Control documental de accesos, independiente de las credenciales de SICODE."""
from datetime import datetime
from app import db

class FormularioUser(db.Model):
    __tablename__ = "formularios_user"
    id = db.Column(db.Integer, primary_key=True)
    personal_id = db.Column(db.Integer, db.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False, index=True)
    creado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False)
    tipo = db.Column(db.String(20), nullable=False, index=True)
    fecha = db.Column(db.Date, nullable=False, index=True)
    ficha = db.Column(db.JSON, nullable=False)
    recursos = db.Column(db.JSON, nullable=False)
    compromiso = db.Column(db.JSON, nullable=False)
    numero_oficio = db.Column(db.String(80))
    vigencia = db.Column(db.Date)
    creado_en = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    firma_fecha = db.Column(db.Date)
    firma_referencia = db.Column(db.String(180))
    firma_registrada_en = db.Column(db.DateTime)
    firma_registrada_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="RESTRICT"))
    ejecutado_en = db.Column(db.DateTime)
    ejecutado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="RESTRICT"))
    boleta_id = db.Column(db.Integer, db.ForeignKey("servicios_soporte_tecnico.id", ondelete="RESTRICT"), index=True)
    persona = db.relationship("PersonalInstitucional")
    creador = db.relationship("Usuario", foreign_keys=[creado_por_id])
    boleta = db.relationship("ServicioSoporteTecnico")
    __table_args__ = (db.CheckConstraint("tipo IN ('CREACION','REINICIO','INACTIVACION','RECTIFICACION')", name="ck_formulario_user_tipo"),)

    @property
    def numero(self):
        return f"CSOD-USR-{self.fecha.year}-{self.id:06d}" if self.id else "Automático"

    @property
    def estado(self):
        return "Ejecutado" if self.ejecutado_en else ("Firmado" if self.firma_registrada_en else "Pendiente de firma")

class AccesoPersonal(db.Model):
    __tablename__ = "accesos_personal_uct"
    id = db.Column(db.Integer, primary_key=True)
    personal_id = db.Column(db.Integer, db.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False, index=True)
    recurso = db.Column(db.String(20), nullable=False)
    cuenta = db.Column(db.String(120), nullable=False, default="")
    perfil = db.Column(db.String(120), nullable=False, default="")
    activo = db.Column(db.Boolean, nullable=False, default=True)
    ultimo_formulario_id = db.Column(db.Integer, db.ForeignKey("formularios_user.id", ondelete="RESTRICT"), nullable=False)
    vigencia = db.Column(db.Date)
    ultimo_formulario = db.relationship("FormularioUser")
    __table_args__ = (
        db.UniqueConstraint("personal_id", "recurso", name="uq_acceso_personal_recurso"),
        db.CheckConstraint("recurso IN ('WINDOWS','EAGLE','CORREO','VPN','CAMARAS','DATACENTER')", name="ck_acceso_personal_recurso"),
    )
