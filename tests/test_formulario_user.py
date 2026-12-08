"""Pruebas funcionales del nuevo control USER. Solo datos ficticios."""
from datetime import date
from io import BytesIO
from types import SimpleNamespace

import pytest
from flask_login import login_user
from openpyxl import load_workbook
from pypdf import PdfReader

from app import create_app, db
from app.models.usuario import Usuario
from app.models.personal_institucional import PersonalInstitucional
from app.models.formulario_user import FormularioUser, AccesoPersonal
from app.models.bitacora import Bitacora
from app.services.formulario_user_service import RECURSOS, TIPOS, COMPROMISO
from app.services.formulario_user_pdf import generar_pdf

BASE = "/coordinacion/seguridad/formulario-user"

@pytest.fixture
def entorno():
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    @app.get("/__prueba_formulario_user_login")
    def acceso():
        login_user(Usuario.query.filter_by(usuario="prueba-formulario-user").one(), fresh=True)
        return "ok"
    with app.app_context():
        db.create_all()
        try:
            u = Usuario(nombre="Técnico de prueba",usuario="prueba-formulario-user",
                password_hash="solo-pruebas",rol=Usuario.ROL_ADMINISTRADOR,activo=True)
            u.debe_cambiar_password = False
            db.session.add(u)
            db.session.commit()
            cliente=app.test_client()
            assert cliente.get("/__prueba_formulario_user_login").status_code==200
            yield cliente,u.id
        finally:
            db.session.remove()
            db.drop_all()

def datos(**kwargs):
    d={"personal_id":"nuevo","nombre":"Persona","apellido":"Ficticia",
       "cui":"0000000000001","puesto":"Analista","jefe_inmediato":"Responsable de prueba",
       "puesto_jefe_inmediato":"Coordinador","coordinacion":"Dirección","activo":"si",
       "fecha":"2026-06-02","recursos":["WINDOWS","EAGLE"],
       "cuenta_WINDOWS":"usuario.prueba","perfil_WINDOWS":"Estándar",
       "cuenta_EAGLE":"monitor.prueba","perfil_EAGLE":"Monitor"}
    d.update(kwargs)
    return d

def test_creacion_integrada_pdf_excel_y_ficha_historica(entorno):
    cliente,uid=entorno
    assert cliente.get(BASE+"/").status_code==200
    assert cliente.get(BASE+"/nuevo").status_code==200
    assert cliente.get(BASE+"/nuevo/CREACION").status_code==200
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos()).status_code==302
    f=FormularioUser.query.one()
    p=PersonalInstitucional.query.one()
    assert f.personal_id==p.id and p.puesto=="Analista"
    assert f.estado=="Pendiente de firma" and AccesoPersonal.query.count()==0
    assert cliente.get(f"{BASE}/{f.id}/").status_code==200
    api=cliente.get(f"{BASE}/personal/{p.id}/datos")
    assert api.status_code==200 and api.json["cui"]==p.cui
    assert "no-store" in api.headers["Cache-Control"]
    p.puesto="Cargo posterior"
    db.session.commit()
    pdf=cliente.get(f"{BASE}/{f.id}/archivo/pdf")
    assert pdf.status_code==200
    reader=PdfReader(BytesIO(pdf.data))
    assert len(reader.pages)==1
    page=reader.pages[0]
    assert tuple(float(x) for x in (page.mediabox.width,page.mediabox.height))==(612.,936.)
    texto=page.extract_text()
    assert "CREACIÓN DE USUARIOS" in texto and "Analista" in texto
    assert "Cargo posterior" not in texto and "SICOIN" not in texto and "VPN" not in texto
    assert "Cuenta de EAGLE/BUDDI" in texto and "Firma del director" in texto
    assert texto.count("02/06/2026")==5
    assert "Fecha de solicitud" not in texto and "No. de solicitud" not in texto
    excel=cliente.get(f"{BASE}/{f.id}/archivo/xlsx")
    assert excel.status_code==200
    assert load_workbook(BytesIO(excel.data)).active.max_row==5
    evento=Bitacora.query.filter_by(accion="CREAR_PERSONAL_INSTITUCIONAL").one()
    assert evento.datos_posteriores["cui"]=="*********0001"

def test_reutilizacion_y_rechazo_de_cui_duplicado(entorno):
    cliente,_=entorno
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos()).status_code==302
    p=PersonalInstitucional.query.one()
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos(nombre="Otra")).status_code==200
    assert FormularioUser.query.count()==1 and PersonalInstitucional.query.count()==1
    assert cliente.post(BASE+"/nuevo/REINICIO",data=datos(personal_id=str(p.id),puesto="Analista II")).status_code==302
    assert PersonalInstitucional.query.count()==1
    assert FormularioUser.query.count()==2
    assert db.session.get(PersonalInstitucional,p.id).puesto=="Analista II"
    assert cliente.get(BASE+"/exportar/pdf").status_code==200

@pytest.mark.parametrize("cambios",[{"recursos":[]},{"recursos":["OTRO"]},{"recursos":["VPN","VPN"]},{"cui":"123"},{"coordinacion":"No catalogada"}])
def test_error_no_crea_persona_ni_formulario(entorno,cambios):
    cliente,_=entorno
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos(**cambios)).status_code==200
    assert PersonalInstitucional.query.count()==0 and FormularioUser.query.count()==0

def test_firmas_y_ejecucion_no_automaticas(entorno):
    cliente,_=entorno
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos()).status_code==302
    f=FormularioUser.query.one()
    p=f.persona
    assert cliente.post(f"{BASE}/{f.id}/ejecucion",data={"confirmacion":"si"}).status_code==302
    assert AccesoPersonal.query.count()==0
    assert cliente.post(f"{BASE}/{f.id}/firma",data={"confirmacion":"si","firma_fecha":"2026-06-02","firma_referencia":"Folio de prueba"}).status_code==302
    assert cliente.post(f"{BASE}/{f.id}/ejecucion",data={"confirmacion":"si"}).status_code==302
    assert AccesoPersonal.query.count()==2
    assert all(a.activo for a in AccesoPersonal.query.all())
    assert cliente.post(f"{BASE}/{f.id}/ejecucion",data={"confirmacion":"si"}).status_code==409
    assert cliente.post(BASE+"/nuevo/INACTIVACION",data=datos(personal_id=str(p.id),recursos=["WINDOWS"])).status_code==302
    nuevo=FormularioUser.query.order_by(FormularioUser.id.desc()).first()
    cliente.post(f"{BASE}/{nuevo.id}/firma",data={"confirmacion":"si","firma_fecha":"2026-06-02","firma_referencia":"Folio 2"})
    cliente.post(f"{BASE}/{nuevo.id}/ejecucion",data={"confirmacion":"si"})
    assert AccesoPersonal.query.filter_by(recurso="WINDOWS").one().activo is False
    assert AccesoPersonal.query.filter_by(recurso="EAGLE").one().activo is True
    assert db.session.get(PersonalInstitucional,p.id).activo is True

def test_privacidad_visor_y_sesion(entorno):
    cliente,uid=entorno
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos()).status_code==302
    f=FormularioUser.query.one()
    u=db.session.get(Usuario,uid)
    u.rol=Usuario.ROL_VISOR
    db.session.commit()
    for url in (BASE+"/",f"{BASE}/{f.id}/archivo/pdf",f"{BASE}/personal/{f.personal_id}/datos",BASE+"/exportar/xlsx"):
        assert cliente.get(url).status_code==403

@pytest.mark.parametrize("tipo",list(TIPOS))
def test_pdf_seis_recursos_una_pagina(tipo):
    f=SimpleNamespace(numero="CSOD-USR-2026-000001",tipo=tipo,fecha=date(2026,6,2),
        ficha={"nombre_completo":"NOMBRE COMPLETO DE PRUEBA EXTENSO",
            "cui":"0000000000001","puesto":"Puesto administrativo de prueba con denominación extensa",
            "jefe_inmediato":"NOMBRE COMPLETO DEL JEFE INMEDIATO DE PRUEBA",
            "puesto_jefe_inmediato":"Puesto del jefe con denominación institucional extensa"},
        recursos=[{"codigo":c,"nombre":n,"cuenta":"cuenta.de.prueba@example.org","perfil":"Perfil autorizado de prueba"} for c,n in RECURSOS.items()],
        compromiso=COMPROMISO,numero_oficio="OFICIO-DE-PRUEBA",vigencia=date(2026,12,31))
    paginas=PdfReader(generar_pdf(f)).pages
    assert len(paginas)==1
    texto=paginas[0].extract_text()
    assert TIPOS[tipo].upper() in texto
    for n in RECURSOS.values():
        assert " ".join(n.split()) in " ".join(texto.split())
    assert texto.count("02/06/2026")==5

def test_exportacion_colectiva_respeta_filtro_y_sanitiza_excel(entorno):
    cliente,_=entorno
    assert cliente.post(BASE+"/nuevo/CREACION",data=datos(cuenta_WINDOWS="=1+1")).status_code==302
    p=PersonalInstitucional.query.one()
    assert cliente.post(BASE+"/nuevo/RECTIFICACION",data=datos(personal_id=str(p.id))).status_code==302
    pdf=cliente.get(BASE+"/exportar/pdf?tipo=CREACION")
    assert pdf.status_code==200 and len(PdfReader(BytesIO(pdf.data)).pages)==1
    xlsx=cliente.get(BASE+"/exportar/xlsx?tipo=CREACION")
    sheet=load_workbook(BytesIO(xlsx.data)).active
    assert sheet.max_row==5 and sheet["J4"].value=="'=1+1"
    assert sheet["E4"].value=="*********0001"


def test_logo_institucional_no_mueve_texto(tmp_path, monkeypatch):
    from PIL import Image
    from app.services import formulario_user_pdf as servicio
    logo = tmp_path / "logo.png"
    monkeypatch.setattr(servicio, "LOGO_MINGOB", logo)
    f = SimpleNamespace(numero="CSOD-USR-2026-000001", tipo="CREACION", fecha=date(2026,6,2),
        ficha={"nombre_completo":"PERSONA DE PRUEBA","cui":"0000000000001","puesto":"Analista",
               "jefe_inmediato":"JEFE DE PRUEBA","puesto_jefe_inmediato":"Director"},
        recursos=[{"codigo":"WINDOWS","nombre":RECURSOS["WINDOWS"],"cuenta":"prueba","perfil":"Usuario"}],
        compromiso=COMPROMISO,numero_oficio=None,vigencia=None)
    sin_logo = PdfReader(servicio.generar_pdf(f))
    Image.new("RGBA",(440,176),(23,54,93,255)).save(logo)
    con_logo = PdfReader(servicio.generar_pdf(f))
    assert len(con_logo.pages)==1
    assert con_logo.pages[0].mediabox == sin_logo.pages[0].mediabox
    assert con_logo.pages[0].extract_text()==sin_logo.pages[0].extract_text()
    assert len(con_logo.pages[0].images)==1
