"""Formulario USER: emisión, consulta y constancia de gestiones documentadas."""
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from app import db
from app.models.formulario_user import FormularioUser, AccesoPersonal
from app.models.personal_institucional import PersonalInstitucional
from app.models.soporte_tecnico import ServicioSoporteTecnico
from app.services.catalogo_institucional import COORDINACIONES
from app.services.bitacora_service import registrar_bitacora
from app.services.personal_uct_service import ampliados, texto, validar_cui, auditable, CAMPOS_AMPLIADOS
from app.services.formulario_user_service import TIPOS, RECURSOS, ICONOS, COMPROMISO, fecha_valida, recursos_form, aplicar_ejecucion
from app.services.formulario_user_pdf import generar_pdf, generar_colectivo, generar_excel

user_bp = Blueprint("formulario_user", __name__, url_prefix="/coordinacion/seguridad/formulario-user")
TZ = ZoneInfo("America/Guatemala")

@user_bp.before_request
@login_required
def proteger():
    # Los formularios contienen CUI completo y datos de acceso.
    if not current_user.puede_modificar:
        abort(403)

@user_bp.after_request
def no_cache(respuesta):
    respuesta.headers["Cache-Control"] = "private, no-store"
    return respuesta

def hoy():
    return datetime.now(TZ).date()

def auditar(accion, f, datos=None):
    registrar_bitacora(accion=accion, modulo="Formulario USER", usuario_id=current_user.id,
        entidad="FormularioUser", entidad_id=f.id, descripcion=f"{accion}: {f.numero}",
        datos_posteriores=datos, commit=False)

def consulta():
    q = request.args.get("q","").strip()[:120]
    tipo = request.args.get("tipo","")
    persona = request.args.get("personal_id", type=int)
    registros = FormularioUser.query.join(PersonalInstitucional, FormularioUser.personal_id == PersonalInstitucional.id)
    if tipo:
        if tipo not in TIPOS:
            abort(400)
        registros = registros.filter(FormularioUser.tipo == tipo)
    if persona:
        registros = registros.filter(FormularioUser.personal_id == persona)
    if q:
        condiciones = [PersonalInstitucional.nombre.ilike("%"+q+"%"), PersonalInstitucional.apellido.ilike("%"+q+"%"),
            (PersonalInstitucional.nombre+" "+PersonalInstitucional.apellido).ilike("%"+q+"%"),
            FormularioUser.ficha["nombre_completo"].as_string().ilike("%"+q+"%")]
        sufijo = q.rsplit("-",1)[-1]
        if sufijo.isascii() and sufijo.isdigit() and len(sufijo)<=9:
            condiciones.append(FormularioUser.id == int(sufijo))
        registros = registros.filter(or_(*condiciones))
    coordinacion = request.args.get("coordinacion","")
    if coordinacion:
        if coordinacion not in COORDINACIONES:
            abort(400)
        registros = registros.filter(PersonalInstitucional.coordinacion == coordinacion)
    try:
        desde = fecha_valida(request.args.get("desde"), "Desde", False)
        hasta = fecha_valida(request.args.get("hasta"), "Hasta", False)
    except ValueError:
        abort(400)
    if desde and hasta and desde > hasta:
        abort(400)
    if desde:
        registros = registros.filter(FormularioUser.fecha >= desde)
    if hasta:
        registros = registros.filter(FormularioUser.fecha <= hasta)
    estado = request.args.get("estado","")
    if estado == "pendiente":
        registros = registros.filter(FormularioUser.firma_registrada_en.is_(None))
    elif estado == "firmado":
        registros = registros.filter(FormularioUser.firma_registrada_en.is_not(None), FormularioUser.ejecutado_en.is_(None))
    elif estado == "ejecutado":
        registros = registros.filter(FormularioUser.ejecutado_en.is_not(None))
    elif estado:
        abort(400)
    return registros.order_by(FormularioUser.id.desc())

@user_bp.get("/")
def inicio():
    registros = consulta().paginate(page=max(1,request.args.get("page",1,type=int)),per_page=25,error_out=False)
    filtros = {k:request.args[k] for k in ("q","tipo","estado","personal_id","coordinacion","desde","hasta") if request.args.get(k)}
    return render_template("formulario_user/inicio.html", registros=registros, tipos=TIPOS,
        filtros=filtros, coordinaciones=COORDINACIONES, conteos={c: FormularioUser.query.filter_by(tipo=c).count() for c in TIPOS})

@user_bp.get("/nuevo")
def elegir():
    return render_template("formulario_user/elegir.html", tipos=TIPOS)

@user_bp.get("/personal/<int:persona_id>/datos")
def datos_personal(persona_id):
    p = db.get_or_404(PersonalInstitucional, persona_id)
    accesos = AccesoPersonal.query.filter_by(personal_id=p.id).all()
    datos = {k: getattr(p,k) for k in ("nombre","apellido","coordinacion","activo",*CAMPOS_AMPLIADOS)}
    datos["accesos"] = {a.recurso:{"cuenta":a.cuenta,"perfil":a.perfil,"activo":a.activo} for a in accesos}
    return jsonify(datos)

def guardar_persona(form, tipo):
    identificador = form.get("personal_id","")
    nuevos = identificador == "nuevo"
    if nuevos:
        nombre = texto(str(form.get("nombre") or "").upper(),100,"Nombre",True)
        apellido = texto(str(form.get("apellido") or "").upper(),120,"Apellido",True)
        p = PersonalInstitucional(nombre=nombre,apellido=apellido)
    else:
        try:
            p = PersonalInstitucional.query.filter_by(id=int(identificador)).with_for_update().first()
        except (ValueError,TypeError):
            p = None
        if p is None:
            raise ValueError("Seleccione una persona válida de PERSONAL UCT.")
    datos = ampliados(form,obligatorio=True)
    validar_cui(datos["cui"],None if nuevos else p.id)
    coordinacion = form.get("coordinacion","")
    if coordinacion not in COORDINACIONES:
        raise ValueError("Seleccione una coordinación válida para PERSONAL UCT.")
    estado = form.get("activo")
    if estado not in ("si","no"):
        raise ValueError("Seleccione el estado de la persona.")
    datos.update(coordinacion=coordinacion,activo=estado=="si")
    if tipo=="CREACION" and not datos["activo"]:
        raise ValueError("Para creación de usuarios el personal debe estar activo.")
    if nuevos:
        posibles = PersonalInstitucional.query.filter_by(nombre=p.nombre,apellido=p.apellido).all()
        if any(not candidato.cui for candidato in posibles):
            raise ValueError("Existe personal con el mismo nombre y sin DPI registrado. Seleccione y complete el registro existente.")
        db.session.add(p)
    anterior = {} if nuevos else {k:getattr(p,k) for k in datos}
    for k,v in datos.items():
        setattr(p,k,v)
    db.session.flush()
    if nuevos or anterior!=datos:
        registrar_bitacora(accion="CREAR_PERSONAL_INSTITUCIONAL" if nuevos else "ACTUALIZAR_PERSONAL_INSTITUCIONAL",
            modulo="PERSONAL UCT", usuario_id=current_user.id, entidad="PersonalInstitucional", entidad_id=p.id,
            descripcion="Actualización integrada desde Formulario USER",
            datos_anteriores=auditable(anterior),
            datos_posteriores=auditable({**datos,"nombre":p.nombre,"apellido":p.apellido}),
            motivo="Registro administrativo de Formulario USER",commit=False)
    return p

@user_bp.route("/nuevo/<tipo>",methods=["GET","POST"])
def nuevo(tipo):
    if tipo not in TIPOS:
        abort(404)
    if request.method=="POST":
        try:
            fecha = fecha_valida(request.form.get("fecha"),"FECHA")
            recursos = recursos_form(request.form)
            vigencia = fecha_valida(request.form.get("vigencia"),"Vigencia",False)
            if vigencia and vigencia<fecha:
                raise ValueError("La vigencia no puede ser anterior a la fecha del formulario.")
            p = guardar_persona(request.form,tipo)
            f = FormularioUser(personal_id=p.id,creado_por_id=current_user.id,tipo=tipo,fecha=fecha,
                ficha={"nombre_completo":p.nombre_completo,**{k:getattr(p,k) for k in CAMPOS_AMPLIADOS}},
                recursos=recursos,compromiso=deepcopy(COMPROMISO),
                numero_oficio=texto(request.form.get("numero_oficio"),80,"Número de oficio"),
                vigencia=vigencia)
            db.session.add(f)
            db.session.flush()
            # Validar que el PDF completo cabe ANTES de confirmar la transacción.
            generar_pdf(f)
            auditar("CREAR_FORMULARIO_USER",f,{"personal_id":p.id,"tipo":tipo,"recursos":[r["codigo"] for r in recursos]})
            db.session.commit()
            flash("Formulario guardado y PERSONAL UCT actualizado.","success")
            return redirect(url_for("formulario_user.detalle",formulario_id=f.id))
        except (ValueError,IntegrityError) as error:
            db.session.rollback()
            flash(str(error) if isinstance(error,ValueError) else "No se guardó: revise los identificadores duplicados.","warning")
    personas = PersonalInstitucional.query.order_by(PersonalInstitucional.nombre,PersonalInstitucional.apellido).all()
    return render_template("formulario_user/nuevo.html",tipo=tipo,tipos=TIPOS,personas=personas,
        recursos=RECURSOS,iconos=ICONOS,coordinaciones=COORDINACIONES,hoy=hoy().isoformat())

@user_bp.get("/<int:formulario_id>/")
def detalle(formulario_id):
    f = db.get_or_404(FormularioUser,formulario_id)
    boletas = ServicioSoporteTecnico.query.filter_by(personal_institucional_id=f.personal_id).order_by(ServicioSoporteTecnico.id.desc()).limit(100).all()
    accesos = AccesoPersonal.query.filter_by(personal_id=f.personal_id).all()
    return render_template("formulario_user/detalle.html",f=f,tipos=TIPOS,recursos=RECURSOS,
        boletas=boletas,accesos=accesos,hoy=hoy().isoformat())

@user_bp.post("/<int:formulario_id>/firma")
def registrar_firma(formulario_id):
    f = FormularioUser.query.filter_by(id=formulario_id).with_for_update().first_or_404()
    if f.firma_registrada_en:
        abort(409)
    try:
        if request.form.get("confirmacion")!="si":
            raise ValueError("Confirme que revisó físicamente el documento con las cuatro firmas.")
        fecha = fecha_valida(request.form.get("firma_fecha"),"Fecha real de recepción")
        if fecha<f.fecha or fecha>hoy():
            raise ValueError("La fecha real debe estar entre la fecha del formulario y hoy.")
        referencia = texto(request.form.get("firma_referencia"),180,"Referencia de archivo físico",True)
        f.firma_fecha=fecha
        f.firma_referencia=referencia
        f.firma_registrada_en=datetime.utcnow()
        f.firma_registrada_por_id=current_user.id
        auditar("REGISTRAR_FIRMA_FORMULARIO_USER",f,{"fecha":fecha.isoformat()})
        db.session.commit()
        flash("Constancia de recepción física registrada.","success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error),"warning")
    return redirect(url_for("formulario_user.detalle",formulario_id=formulario_id))

@user_bp.post("/<int:formulario_id>/ejecucion")
def confirmar_ejecucion(formulario_id):
    f = FormularioUser.query.filter_by(id=formulario_id).with_for_update().first_or_404()
    if f.ejecutado_en:
        abort(409)
    try:
        if not f.firma_registrada_en or request.form.get("confirmacion")!="si":
            raise ValueError("Se requiere constancia de firmas y confirmación de ejecución efectiva.")
        # Serializa todas las confirmaciones de una misma persona.
        PersonalInstitucional.query.filter_by(id=f.personal_id).with_for_update().one()
        boleta_id=request.form.get("boleta_id","")
        if boleta_id:
            try:
                boleta=db.session.get(ServicioSoporteTecnico,int(boleta_id))
            except ValueError:
                boleta=None
            if not boleta or boleta.personal_institucional_id!=f.personal_id:
                raise ValueError("La boleta no pertenece a la persona del formulario.")
            f.boleta_id=boleta.id
        omitidos=aplicar_ejecucion(f)
        f.ejecutado_en=datetime.utcnow()
        f.ejecutado_por_id=current_user.id
        auditar("CONFIRMAR_EJECUCION_USER",f,{"boleta_id":f.boleta_id,"recursos_historicos":omitidos})
        db.session.commit()
        flash("Ejecución documentada. "+("Los accesos más recientes se conservaron." if omitidos else "Registro de accesos actualizado."),"success")
    except (ValueError,IntegrityError) as error:
        db.session.rollback()
        flash(str(error) if isinstance(error,ValueError) else "No se guardó la ejecución. Intente nuevamente.","warning")
    return redirect(url_for("formulario_user.detalle",formulario_id=formulario_id))

def descargar(formularios, formato, individual=False):
    if formato not in ("pdf","xlsx"):
        abort(404)
    if not formularios:
        flash("No existen formularios para exportar.","warning")
        return redirect(url_for("formulario_user.inicio"))
    if formato=="pdf":
        memoria=generar_pdf(formularios[0]) if individual else generar_colectivo(formularios)
        mime="application/pdf"
    else:
        memoria=generar_excel(formularios,current_user.usuario,datetime.now(TZ).strftime("%d/%m/%Y %H:%M"),individual)
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    registrar_bitacora(accion="EXPORTAR_FORMULARIO_USER",modulo="Formulario USER",usuario_id=current_user.id,
        entidad="FormularioUser",entidad_id=formularios[0].id if individual else None,
        datos_posteriores={"formato":formato,"total":len(formularios)})
    return send_file(memoria,mimetype=mime,as_attachment=True,
        download_name=(formularios[0].numero if individual else "SICODE-UCT_Formularios_USER")+"."+formato)

@user_bp.get("/<int:formulario_id>/archivo/<formato>")
def archivo(formulario_id,formato):
    return descargar([db.get_or_404(FormularioUser,formulario_id)],formato,True)

@user_bp.get("/exportar/<formato>")
def exportar(formato):
    registros=consulta().limit(501).all()
    if len(registros)>500:
        flash("Acote los filtros a un máximo de 500 registros por exportación.","warning")
        return redirect(url_for("formulario_user.inicio"))
    return descargar(registros,formato)
