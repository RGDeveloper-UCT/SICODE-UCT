from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import or_
from app import db
from app.models.recepcion_documental import RecepcionDocumental as RD
from app.models.personal_institucional import PersonalInstitucional
from app.services.bitacora_service import registrar_bitacora

recepcion_documental_bp = Blueprint("recepcion_documental", __name__, url_prefix="/recepcion-documental")
TIPOS = {"OFICIO": "Oficio", "PROVIDENCIA": "Providencia"}
TZ = ZoneInfo("America/Guatemala")

def ahora():
    return datetime.now(TZ).replace(tzinfo=None, microsecond=0)

def listado(errores=None, status=200):
    q = request.args.get("q", "").strip()[:120]
    tipo = request.args.get("tipo", "")
    consulta = RD.query
    if q:
        patron = "%" + q + "%"
        filtros = [RD.numero.ilike(patron), RD.entregado_por.ilike(patron), RD.descripcion.ilike(patron)]
        sufijo = q.upper().removeprefix("RD-")
        if sufijo.isascii() and sufijo.isdigit() and len(sufijo) <= 9:
            filtros.append(RD.id == int(sufijo))
        consulta = consulta.filter(or_(*filtros))
    if tipo in TIPOS:
        consulta = consulta.filter(RD.tipo == tipo)
    else:
        tipo = ""
    paginacion = consulta.order_by(RD.fecha_hora.desc(), RD.id.desc()).paginate(
        page=max(1, request.args.get("page", 1, type=int)), per_page=40, error_out=False)
    hoy = ahora().replace(hour=0, minute=0, second=0)
    personas = PersonalInstitucional.query.filter_by(activo=True).order_by(
        PersonalInstitucional.nombre, PersonalInstitucional.apellido).all() if current_user.puede_modificar else []
    return render_template("recepcion_documental/inicio.html", tipos=TIPOS, q=q, tipo=tipo,
        paginacion=paginacion, personas=personas, total=RD.query.count(),
        total_hoy=RD.query.filter(RD.fecha_hora >= hoy, RD.fecha_hora < hoy + timedelta(days=1)).count(),
        form_data=request.form, errores=errores or []), status

@recepcion_documental_bp.route("/", methods=["GET", "POST"])
@login_required
def inicio():
    if request.method == "GET":
        return listado()
    if not current_user.puede_modificar:
        abort(403)
    tipo = request.form.get("tipo", "")
    numero = request.form.get("numero", "").strip()
    descripcion = request.form.get("descripcion", "").strip()
    personal_id = request.form.get("personal_id", type=int)
    folios = request.form.get("folios", type=int)
    persona = PersonalInstitucional.query.filter_by(id=personal_id, activo=True).first() if personal_id and 0 < personal_id <= 2147483647 else None
    errores = []
    if tipo not in TIPOS: errores.append("Seleccione oficio o providencia.")
    if not numero or len(numero) > 120: errores.append("Ingrese un número documental de hasta 120 caracteres.")
    if not persona: errores.append("Seleccione personal activo de PERSONAL UCT.")
    if folios is None or not 1 <= folios <= 2147483647: errores.append("Ingrese una cantidad entera positiva de folios.")
    if not descripcion or len(descripcion) > 500: errores.append("Ingrese una descripción de hasta 500 caracteres.")
    ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if errores:
        return (jsonify(ok=False, errores=errores), 400) if ajax else listado(errores, 400)
    registro = RD(tipo=tipo, numero=numero, descripcion=descripcion, folios=folios,
        personal_id=persona.id, entregado_por=persona.nombre_completo, coordinacion=persona.coordinacion,
        recibido_por=current_user.nombre, usuario_id=current_user.id, fecha_hora=ahora())
    db.session.add(registro)
    db.session.flush()
    registrar_bitacora(accion="REGISTRAR_RECEPCION_DOCUMENTAL", modulo="R.D.", usuario_id=current_user.id,
        entidad="RecepcionDocumental", entidad_id=registro.id, descripcion=f"Recepción {registro.correlativo}",
        datos_posteriores={"correlativo": registro.correlativo, "tipo": tipo, "numero": numero,
            "personal_id": persona.id, "folios": folios, "fecha_hora": registro.fecha_hora.isoformat()}, commit=False)
    db.session.commit()
    flash(f"Recepción {registro.correlativo} registrada.", "success")
    pdf_url = url_for("recepcion_documental.pdf", registro_id=registro.id)
    if ajax:
        return jsonify(ok=True, pdf_url=pdf_url, panel_url=url_for("recepcion_documental.inicio"))
    return redirect(pdf_url)

def generar_pdf(r):
    memoria = BytesIO()
    doc = SimpleDocTemplate(memoria, pagesize=letter, leftMargin=40, rightMargin=40, topMargin=32, bottomMargin=32)
    normal = ParagraphStyle("RD", fontName="Helvetica", fontSize=10, leading=13, splitLongWords=True)
    centro = ParagraphStyle("RDcentro", parent=normal, alignment=1)
    titulo = ParagraphStyle("RDtitulo", parent=centro, fontName="Helvetica-Bold", fontSize=14, leading=17)
    def p(valor, estilo=normal):
        return Paragraph(escape(str(valor or "")), estilo)
    def tabla(filas, anchos, encabezado=False):
        t = Table(filas, colWidths=anchos)
        reglas = [("GRID",(0,0),(-1,-1),0.5,colors.HexColor("#9ca3af")),
            ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),8),
            ("BOTTOMPADDING",(0,0),(-1,-1),8)]
        if encabezado:
            reglas += [("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e5e7eb"))]
        t.setStyle(TableStyle(reglas))
        return t
    elementos = [p("SICODE-UCT", centro), p("UNIDAD DE CONTROL TELEMÁTICO", centro),
        p("BOLETA DE RECEPCIÓN DE DOCUMENTOS", titulo), p("R.D.", centro), Spacer(1,12),
        tabla([[p("Correlativo: "+r.correlativo), p("Fecha: "+r.fecha_hora.strftime("%d/%m/%Y")),
            p("Hora: "+r.fecha_hora.strftime("%H:%M:%S"))]], [172,172,172]), Spacer(1,14)]
    filas = [[p("CAMPO"),p("DATOS DE RECEPCIÓN")]]
    for etiqueta, valor in [("Tipo",TIPOS[r.tipo]),("No. de documento",r.numero),("Entregado por",r.entregado_por),
        ("Coordinación",r.coordinacion),("Folios",r.folios),("Descripción",r.descripcion),("Recibido por",r.recibido_por)]:
        filas.append([p(etiqueta),p(valor)])
    elementos += [tabla(filas,[130,386],True),Spacer(1,20),
        tabla([[p("ENTREGADO POR",centro),p("RECIBIDO POR",centro)],
            [Paragraph("<br/><br/>____________________________",centro),Paragraph("<br/><br/>____________________________",centro)],
            [p("Nombre y firma",centro),p("Nombre y firma",centro)]],[258,258],True),
        Spacer(1,12),p("Registro administrativo. Fecha y hora de Guatemala asignadas por SICODE."),
        Spacer(1,12),tabla([[p("SELLO",centro),p(" ")],[p(" "),p(" ")]],[130,386],True)]
    doc.build(elementos)
    memoria.seek(0)
    return memoria

@recepcion_documental_bp.get("/<int:registro_id>/pdf")
@login_required
def pdf(registro_id):
    r = db.get_or_404(RD, registro_id)
    archivo = generar_pdf(r)
    registrar_bitacora(accion="CONSULTAR_BOLETA_RD_PDF", modulo="R.D.", usuario_id=current_user.id,
        entidad="RecepcionDocumental", entidad_id=r.id, descripcion=f"Consulta de boleta {r.correlativo}",
        datos_posteriores={"correlativo":r.correlativo})
    return send_file(archivo, mimetype="application/pdf", as_attachment=False, download_name=r.correlativo+".pdf")
