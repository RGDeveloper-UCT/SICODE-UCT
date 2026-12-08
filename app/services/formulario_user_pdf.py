"""PDF oficio 8.5 x 13. Sin iconos; no trunca ni deja desbordar el contenido."""
from io import BytesIO
from pathlib import Path
import logging
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle
from pypdf import PdfWriter
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from app.services.formulario_user_service import TIPOS
from app.services.personal_uct_service import enmascarar_cui

ANCHO, ALTO = 612, 936
MARGEN = 30
AZUL = colors.HexColor("#17365D")
BORDE = colors.HexColor("#AAB8C8")
ANCHO_UTIL = ANCHO - 2*MARGEN
LOGO_MINGOB = Path(__file__).resolve().parents[1] / 'static' / 'img' / 'mingob_uct_logo.png'


def _dibujar_logo(c):
    # Área libre a la izquierda de las tres líneas centradas del encabezado.
    # No participa en el flujo de texto ni altera las coordenadas existentes.
    if not LOGO_MINGOB.is_file():
        return
    try:
        imagen = ImageReader(str(LOGO_MINGOB))
        ancho, alto = imagen.getSize()
        escala = min(120 / ancho, 39 / alto)
        w, h = ancho * escala, alto * escala
        c.drawImage(imagen, MARGEN, ALTO - MARGEN - h, width=w, height=h, mask='auto')
    except (OSError, ValueError):
        logging.getLogger(__name__).warning('No se pudo cargar el logo institucional de Formulario USER', exc_info=True)


def _fecha(valor):
    return valor.strftime("%d/%m/%Y") if valor else ""

def _p(texto, estilo):
    return Paragraph(escape(str(texto or "")), estilo)

def _layout(f, fuente):
    normal = ParagraphStyle("user", fontName="Helvetica", fontSize=fuente, leading=fuente*1.23, textColor=colors.HexColor("#1F2937"))
    negrita = ParagraphStyle("userb", parent=normal, fontName="Helvetica-Bold")
    blanco = ParagraphStyle("usert", parent=negrita, textColor=colors.white)
    centro = ParagraphStyle("userc", parent=normal, alignment=1)
    titulo = ParagraphStyle("userh", parent=negrita, fontSize=12, leading=15, alignment=1, textColor=AZUL)
    subtitulo = ParagraphStyle("users", parent=titulo, fontSize=11, leading=14)
    piezas = []
    def agregar(obj, espacio=3):
        w,h = obj.wrap(ANCHO_UTIL, ALTO)
        piezas.append((obj, w, h, espacio))
    def seccion(nombre):
        t = Table([[_p(nombre, blanco)]], colWidths=[ANCHO_UTIL])
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),AZUL),("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
        agregar(t, 4)
    def tabla(filas, anchos, encabezado=False):
        t = Table(filas, colWidths=anchos)
        reglas = [("GRID",(0,0),(-1,-1),.35,BORDE),("VALIGN",(0,0),(-1,-1),"TOP"),
                   ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
                   ("LEFTPADDING",(0,0),(-1,-1),5),("RIGHTPADDING",(0,0),(-1,-1),5)]
        if encabezado:
            reglas.append(("BACKGROUND",(0,0),(-1,0),colors.HexColor("#E7EDF4")))
        t.setStyle(TableStyle(reglas))
        agregar(t, 6)
    for linea in ("MINISTERIO DE GOBERNACIÓN", "UNIDAD DE CONTROL TELEMÁTICO", "Coordinación de Sistematización y Ordenamiento de Datos"):
        agregar(_p(linea, centro), 1)
    agregar(_p("SICODE-UCT", titulo), 3)
    agregar(_p("FORMULARIO DE ADMINISTRACIÓN DE USUARIOS", titulo), 1)
    agregar(_p(TIPOS[f.tipo].upper(), subtitulo), 5)
    agregar(_p(f"No. de control: {f.numero}     FECHA: {_fecha(f.fecha)}     {f.compromiso['codigo']} / V{f.compromiso['version']}", negrita), 7)
    seccion("I. IDENTIFICACIÓN DEL USUARIO")
    ficha = f.ficha
    tabla([[_p(etiqueta,negrita),_p(ficha[clave],normal)] for etiqueta,clave in
        (("Nombre completo","nombre_completo"),("DPI/CUI","cui"),("Puesto","puesto"),("Jefe inmediato","jefe_inmediato"),("Puesto del jefe inmediato","puesto_jefe_inmediato"))],
        [142,ANCHO_UTIL-142])
    seccion("II. ADMINISTRACIÓN DE CUENTAS Y ACCESOS")
    filas = [[_p(x,negrita) for x in ("Recurso tecnológico","Cuenta / usuario","Perfil / acceso")]]
    filas += [[_p(r[k],normal) for k in ("nombre","cuenta","perfil")] for r in f.recursos]
    tabla(filas,[216,168,ANCHO_UTIL-384],True)
    vigencia = _fecha(f.vigencia) if f.vigencia else ("No aplica" if f.tipo=="INACTIVACION" else "Durante funciones autorizadas")
    agregar(_p("Vigencia: "+vigencia+("    Oficio de autorización: "+f.numero_oficio if f.numero_oficio else ""),normal),5)
    seccion("III. OBLIGACIONES Y COMPROMISO DE SEGURIDAD")
    for item in f.compromiso["obligaciones"]:
        agregar(_p(item,normal),3)
    agregar(_p(f.compromiso["declaracion"],negrita),6)
    seccion("IV. RECOMENDACIONES DE SEGURIDAD Y REPORTE DE INCIDENTES")
    for item in f.compromiso["recomendaciones"]:
        agregar(_p(item,normal),3)
    agregar(_p(f.compromiso["canales"],negrita),5)
    seccion("V. FIRMAS Y CONSTANCIA")
    return piezas, sum(h+esp for _,_,h,esp in piezas)

def generar_pdf(formulario):
    # Reserva independiente de 105 pt para firmas y pie de página.
    disponible = ALTO - 2*MARGEN - 105
    for fuente in (10,9.5,9,8.5):
        piezas, altura = _layout(formulario, fuente)
        if altura <= disponible:
            break
    else:
        raise ValueError("El contenido excede una hoja oficio legible. Reduzca las descripciones de cuenta y perfil sin omitir datos esenciales.")
    memoria = BytesIO()
    c = Canvas(memoria, pagesize=(ANCHO, ALTO))
    c.setTitle(formulario.numero)
    _dibujar_logo(c)
    y = ALTO-MARGEN
    for obj,w,h,espacio in piezas:
        obj.drawOn(c, MARGEN+(ANCHO_UTIL-w)/2, y-h)
        y -= h+espacio
    linea_y = 86
    c.setStrokeColor(AZUL)
    c.setFillColor(AZUL)
    paso = ANCHO_UTIL/4
    for i, (etiqueta, descripcion) in enumerate((("Firma del usuario","Aceptación de responsabilidades"),("Firma del jefe inmediato","Autorización"),("Firma del técnico","Registro de gestión"),("Firma del director","Autorización de Dirección"))):
        x = MARGEN + i*paso
        c.line(x+7,linea_y,x+paso-7,linea_y)
        c.setFont("Helvetica-Bold",8.5)
        c.drawCentredString(x+paso/2,linea_y-13,etiqueta)
        c.setFont("Helvetica",7.5)
        c.drawCentredString(x+paso/2,linea_y-24,descripcion)
        c.setFont("Helvetica",8.5)
        c.drawCentredString(x+paso/2,linea_y-36,"Fecha: "+_fecha(formulario.fecha))
    c.line(MARGEN,32,ANCHO-MARGEN,32)
    c.setFont("Helvetica",8)
    c.drawString(MARGEN,20,"SICODE-UCT · Uso interno institucional · Formulario USER")
    c.drawRightString(ANCHO-MARGEN,20,"Página 1 de 1")
    c.showPage()
    c.save()
    memoria.seek(0)
    return memoria

def generar_colectivo(formularios):
    escritor = PdfWriter()
    for formulario in formularios:
        escritor.append(generar_pdf(formulario))
    memoria = BytesIO()
    escritor.write(memoria)
    memoria.seek(0)
    return memoria

def _seguro(valor):
    if isinstance(valor,str) and valor.lstrip().startswith(("=","+","-","@")):
        return "'"+valor
    return valor

def generar_excel(formularios, usuario, fecha_exportacion, individual=False):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Formulario USER"
    hoja.append(["SICODE-UCT | Registro de administración de usuarios"])
    hoja.append([f"Exportado por: {usuario} | {fecha_exportacion}"])
    hoja.append(["Control","Fecha","Tipo","Nombre completo","DPI/CUI" if individual else "DPI/CUI (parcial)","Puesto","Jefe inmediato","Puesto del jefe","Recurso","Cuenta / usuario","Perfil / acceso","Oficio","Vigencia","Estado","Firma registrada","Referencia física","Boleta"])
    for f in formularios:
        for r in f.recursos:
            hoja.append([_seguro(v) for v in (
                f.numero,_fecha(f.fecha),TIPOS[f.tipo],f.ficha["nombre_completo"],
                f.ficha["cui"] if individual else enmascarar_cui(f.ficha["cui"]),
                f.ficha["puesto"],f.ficha["jefe_inmediato"],f.ficha["puesto_jefe_inmediato"],
                r["nombre"],r["cuenta"],r["perfil"],f.numero_oficio or "",_fecha(f.vigencia),f.estado,
                _fecha(f.firma_fecha),f.firma_referencia or "",f.boleta.numero_boleta if f.boleta else "")])
    for celda in hoja[3]:
        celda.font = Font(bold=True,color="FFFFFF")
        celda.fill = PatternFill("solid",fgColor="17365D")
        celda.alignment = Alignment(wrap_text=True)
    for i in range(1,18):
        hoja.column_dimensions[get_column_letter(i)].width = 32 if i in (4,7,9) else 24
    hoja.freeze_panes = "A4"
    hoja.auto_filter.ref = f"A3:Q{max(3,hoja.max_row)}"
    memoria = BytesIO()
    libro.save(memoria)
    memoria.seek(0)
    return memoria
