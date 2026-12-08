"""Reglas y catálogos del control USER. No ejecuta operaciones en sistemas externos."""
from datetime import date
from app import db
from app.models.formulario_user import AccesoPersonal
from app.services.personal_uct_service import texto

TIPOS = {"CREACION": "Creación de usuarios", "REINICIO": "Reinicio de usuarios", "INACTIVACION": "Inactivación de usuarios", "RECTIFICACION": "Rectificación de usuarios"}
RECURSOS = {"WINDOWS": "Cuenta de usuario de equipo de cómputo", "EAGLE": "Cuenta de EAGLE/BUDDI", "CORREO": "Correo institucional", "VPN": "VPN", "CAMARAS": "Acceso a cámaras de la Unidad", "DATACENTER": "Acceso a Datacenter"}
ICONOS = {"WINDOWS": "🖥️", "EAGLE": "📍", "CORREO": "✉️", "VPN": "🔒", "CAMARAS": "📷", "DATACENTER": "🗄️"}
# Se congela una copia de los textos en cada registro emitido.
COMPROMISO = {
    "codigo": "FR-CSOD-CCT-03.1-01", "version": "02",
    "obligaciones": [
        "Contraseñas y autenticación. Utilizar contraseñas de 12 caracteres o más, combinando mayúsculas, minúsculas, números y caracteres especiales. Cambiarlas cada tres meses y de inmediato ante sospecha de exposición (por ejemplo, divulgación accidental, phishing, filtración de credenciales o acceso no autorizado); no compartirlas ni reutilizarlas. Habilitar el doble factor cuando esté disponible y no compartir códigos.",
        "Uso seguro de recursos. Utilizar equipos y cuentas únicamente para funciones autorizadas. Bloquear el equipo al ausentarse y cerrar sesiones al finalizar. No instalar software ni conectar dispositivos externos sin autorización; mantener activas las protecciones institucionales.",
        "Confidencialidad y privilegios. Proteger la información institucional; no divulgarla, copiarla ni transferirla sin autorización. Utilizar solo los canales, cuentas, roles y privilegios asignados e informar accesos indebidos o cambios de funciones.",
    ],
    "declaracion": "Declaración. Declaro conocer y aceptar las responsabilidades y buenas prácticas del Oficio Circular UCT-CCT-CSOD-0025-2026/RAAA/wogh RC/202618857, del 2 de junio de 2026. Me comprometo a cumplirlas durante la vigencia de mis accesos y preservar la confidencialidad aplicable después de finalizar mis funciones.",
    "recomendaciones": [
        "Phishing y navegación segura. Verificar remitentes, dominios, enlaces y adjuntos antes de interactuar. Evitar sitios y descargas sospechosas; no ingresar credenciales en páginas no verificadas y confirmar comunicaciones dudosas por medios oficiales.",
        "Incidentes y trazabilidad. Reportar de inmediato accesos no reconocidos, alertas o posibles fugas de información. No continuar interactuando con contenido sospechoso; preservar evidencias y seguir las instrucciones técnicas. Las actividades pueden estar sujetas a registros, controles y auditorías institucionales.",
    ],
    "canales": "Canales autorizados de reporte: CSOD · Extensiones 124 y/o 126 · coordinacionsistematizacionuct@gmail.com",
}

def fecha_valida(valor, etiqueta, requerida=True):
    if not valor and not requerida:
        return None
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{etiqueta}: fecha inválida.") from None

def recursos_form(form):
    codigos = form.getlist("recursos")
    if not codigos or len(codigos) != len(set(codigos)) or any(c not in RECURSOS for c in codigos):
        raise ValueError("Seleccione uno o varios recursos válidos, sin repetir.")
    return [
        {"codigo": c, "nombre": RECURSOS[c],
         "cuenta": texto(form.get("cuenta_" + c), 120, "Cuenta / identificación") or "",
         "perfil": texto(form.get("perfil_" + c), 120, "Perfil / acceso") or ""}
        for c in RECURSOS if c in codigos
    ]

def aplicar_ejecucion(formulario):
    """El solicitante documenta una ejecución ya realizada. No cambia cuentas externas."""
    omitidos = []
    for recurso in formulario.recursos:
        codigo = recurso["codigo"]
        acceso = AccesoPersonal.query.filter_by(personal_id=formulario.personal_id, recurso=codigo).with_for_update().first()
        anterior = acceso.ultimo_formulario if acceso else None
        if anterior and (anterior.fecha, anterior.id) > (formulario.fecha, formulario.id):
            omitidos.append(codigo)
            continue
        if acceso is None:
            acceso = AccesoPersonal(personal_id=formulario.personal_id, recurso=codigo,
                cuenta=recurso["cuenta"], perfil=recurso["perfil"],
                activo=formulario.tipo != "INACTIVACION", vigencia=formulario.vigencia,
                ultimo_formulario_id=formulario.id)
            db.session.add(acceso)
        else:
            if formulario.tipo in ("CREACION", "RECTIFICACION"):
                if recurso["cuenta"]:
                    acceso.cuenta = recurso["cuenta"]
                if recurso["perfil"]:
                    acceso.perfil = recurso["perfil"]
                if formulario.tipo == "CREACION":
                    acceso.activo = True
                if formulario.vigencia is not None:
                    acceso.vigencia = formulario.vigencia
            elif formulario.tipo == "INACTIVACION":
                acceso.activo = False
            # REINICIO no modifica la cuenta, permisos, vigencia ni estado.
            acceso.ultimo_formulario_id = formulario.id
    return omitidos
