from app import db

class RecepcionDocumental(db.Model):
    __tablename__ = "recepciones_documentales"
    __table_args__ = (
        db.CheckConstraint("tipo IN ('OFICIO','PROVIDENCIA')", name="ck_rd_tipo"),
        db.CheckConstraint("folios > 0", name="ck_rd_folios"),
    )
    id = db.Column(db.Integer, primary_key=True)
    tipo = db.Column(db.String(20), nullable=False, index=True)
    numero = db.Column(db.String(120), nullable=False, index=True)
    personal_id = db.Column(db.Integer, db.ForeignKey("personal_institucional.id", ondelete="RESTRICT"), nullable=False, index=True)
    entregado_por = db.Column(db.String(221), nullable=False)
    coordinacion = db.Column(db.String(160), nullable=False)
    recibido_por = db.Column(db.String(220), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="RESTRICT"), nullable=False)
    fecha_hora = db.Column(db.DateTime, nullable=False, index=True)
    folios = db.Column(db.Integer, nullable=False)
    descripcion = db.Column(db.String(500), nullable=False)

    @property
    def correlativo(self):
        return f"RD-{self.id:06d}" if self.id else "RD-PENDIENTE"
