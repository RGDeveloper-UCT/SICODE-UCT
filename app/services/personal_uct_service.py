"""Validación compartida de datos ampliados. No registra CUI completo en auditoría."""
import re
from app.models.personal_institucional import PersonalInstitucional

CAMPOS_AMPLIADOS = {"cui": 13, "puesto": 160, "jefe_inmediato": 220, "puesto_jefe_inmediato": 160}

def texto(valor, largo, etiqueta, obligatorio=False):
    valor = " ".join(str(valor or "").split())
    if len(valor) > largo:
        raise ValueError(f"{etiqueta}: máximo {largo} caracteres.")
    if obligatorio and not valor:
        raise ValueError(f"{etiqueta} es obligatorio.")
    return valor or None

def ampliados(form, obligatorio=False):
    datos = {}
    for campo, largo in CAMPOS_AMPLIADOS.items():
        if campo not in form and not obligatorio:
            continue
        dato = texto(form.get(campo), largo, campo.replace("_", " ").upper(), obligatorio)
        if campo == "cui" and dato and not re.fullmatch(r"[0-9]{13}", dato):
            raise ValueError("El DPI/CUI debe contener exactamente 13 dígitos.")
        datos[campo] = dato
    return datos

def validar_cui(cui, persona_id=None):
    if cui:
        q = PersonalInstitucional.query.filter_by(cui=cui)
        if persona_id is not None:
            q = q.filter(PersonalInstitucional.id != persona_id)
        if q.first():
            raise ValueError("El DPI/CUI ya pertenece a un registro de PERSONAL UCT. Seleccione esa persona.")

def enmascarar_cui(cui):
    return "*********" + cui[-4:] if cui else ""

def auditable(datos):
    datos = dict(datos)
    if "cui" in datos:
        datos["cui"] = enmascarar_cui(datos["cui"])
    return datos
