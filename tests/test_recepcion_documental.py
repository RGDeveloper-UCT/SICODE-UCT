"""Pruebas de recepción documental con datos ficticios."""
from io import BytesIO
import pytest
from flask_login import login_user
from pypdf import PdfReader
from app import create_app, db
from app.models import Usuario, PersonalInstitucional, RecepcionDocumental, Bitacora

BASE = "/recepcion-documental/"
AJAX = {"X-Requested-With": "XMLHttpRequest"}

@pytest.fixture
def entorno():
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    @app.get("/__rd_login")
    def acceso():
        login_user(Usuario.query.filter_by(usuario="prueba-rd").one(), fresh=True)
        return "ok"
    with app.app_context():
        db.create_all()
        try:
            u = Usuario(nombre="Receptor ficticio", usuario="prueba-rd", password_hash="prueba",
                rol=Usuario.ROL_ADMINISTRADOR, activo=True)
            u.debe_cambiar_password = False
            p = PersonalInstitucional(nombre="Persona", apellido="Ficticia", coordinacion="Dirección", activo=True)
            db.session.add_all([u,p])
            db.session.commit()
            cliente = app.test_client()
            assert cliente.get("/__rd_login").status_code == 200
            yield cliente, u, p
        finally:
            db.session.remove()
            db.drop_all()

def datos(p, **cambios):
    d = dict(tipo="OFICIO", numero="OF-001/2026", personal_id=str(p.id),
        folios="5", descripcion="Metadatos de prueba")
    d.update(cambios)
    return d

@pytest.mark.parametrize("tipo", ["OFICIO", "PROVIDENCIA"])
def test_registro_pdf_historial(entorno, tipo):
    c,u,p = entorno
    assert c.get(BASE).status_code == 200
    respuesta = c.post(BASE, data=datos(p,tipo=tipo), headers=AJAX)
    assert respuesta.status_code == 200
    r = RecepcionDocumental.query.one()
    assert r.tipo == tipo and r.folios == 5 and r.usuario_id == u.id
    assert r.personal_id == p.id and r.entregado_por == p.nombre_completo
    assert r.correlativo.startswith("RD-")
    p.nombre = "Actualizado"
    db.session.commit()
    pdf = c.get(respuesta.json["pdf_url"])
    assert pdf.status_code == 200 and pdf.mimetype == "application/pdf"
    paginas = PdfReader(BytesIO(pdf.data)).pages
    assert len(paginas) == 1
    texto = paginas[0].extract_text()
    assert "PERSONA FICTICIA" in texto and "OF-001/2026" in texto
    assert "ACTUALIZADO" not in texto
    assert c.get(BASE+"?q=OF-001").status_code == 200
    assert Bitacora.query.filter_by(accion="REGISTRAR_RECEPCION_DOCUMENTAL").count() == 1

@pytest.mark.parametrize("cambios", [{"tipo":"OTRO"},{"folios":"0"},{"folios":"1.5"},{"numero":""},{"personal_id":"999999"},{"descripcion":""}])
def test_rechazo(entorno,cambios):
    c,u,p = entorno
    assert c.post(BASE,data=datos(p,**cambios),headers=AJAX).status_code == 400
    assert RecepcionDocumental.query.count() == 0

def test_inactivo_y_visor(entorno):
    c,u,p = entorno
    p.activo = False
    db.session.commit()
    assert c.post(BASE,data=datos(p),headers=AJAX).status_code == 400
    p.activo = True
    u.rol = Usuario.ROL_VISOR
    db.session.commit()
    assert c.get(BASE).status_code == 200
    assert c.post(BASE,data=datos(p),headers=AJAX).status_code == 403
    assert RecepcionDocumental.query.count() == 0
