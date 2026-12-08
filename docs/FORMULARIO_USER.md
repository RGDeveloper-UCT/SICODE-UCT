# Formulario USER — Control de Seguridad Informática

## Ubicación y operación
Coordinación → Inventario Tecnológico → Formulario USER, junto a PERSONAL UCT.
Elija primero Creación, Reinicio, Inactivación o Rectificación; luego seleccione
personal existente o agregue uno nuevo, complete los datos, marque solo los
recursos de la gestión y guarde. El PDF se obtiene desde el detalle y no imprime
coordinación, estado de personal, inventario, motivo ni justificación.
La fecha del encabezado se reutiliza en las cuatro líneas de firma física.
El documento usa oficio de 612 × 936 pt (8.5 × 13 pulgadas). Una sola plantilla,
sin iconografía en el impreso. El contenido de seguridad reproduce la Demo 03.

## Alcance e integridad
- PERSONAL UCT conserva sus IDs y sus relaciones actuales. Se agregan CUI
  (texto de 13 dígitos, único cuando se informa), puesto, jefe inmediato y
  puesto del jefe inmediato. Son opcionales para el legado y obligatorios
  al emitir un Formulario USER. Los jefes se capturan como texto; no se crean
  nuevas personas por indicar un jefe.
- Los registros USER conservan la ficha de emisión, recursos y versión/texto del
  compromiso. No se editan ni eliminan formularios emitidos. Las correcciones
  se registran mediante un formulario de rectificación.
- No se crean cuentas externas ni se almacenan contraseñas, códigos MFA,
  archivos firmados o imágenes de firmas. El registro de firma es una constancia
  administrativa de recepción física con fecha real y referencia de archivo.
  No equivale a firma electrónica. La ejecución requiere confirmación posterior.
- Accesos documentados: un registro actual por persona y recurso, con historial
  en formularios. Creación activa; reinicio no cambia privilegios ni reactiva;
  inactivación no cambia el estado laboral; rectificación conserva el estado
  previo. Una gestión histórica no sobrescribe una más reciente.
- Soporte Técnico recupera el puesto si está disponible y permite consultar
  el historial USER. La boleta opcional de ejecución debe pertenecer a la persona.
- Administradores y usuarios autorizados con puede_modificar pueden acceder a
  USER; los visores no. El CUI se enmascara en listados, exportación colectiva
  Excel, exportación del directorio y auditoría. Los PDF y Excel individuales
  son documentos de uso interno con CUI completo. No buscar CUI en una URL.
- Reporte colectivo PDF: un formulario oficio por página. Excel: una fila por
  recurso seleccionado. Las exportaciones colectivas respetan los filtros y
  admiten hasta 500 formularios por descarga.
- Correlativo general por ID de base de datos y año de FECHA; no reinicia cada
  año. Un salto de secuencia no implica pérdida documental.
- Los logotipos no se incorporan porque no se identificaron archivos oficiales
  aprobados en la revisión; permanece el encabezado textual institucional.

## Validación antes del despliegue
La migración uuser20261208 parte de simpt20261103. Agrega columnas opcionales e
índice único, y crea dos tablas sin alterar registros anteriores. El downgrade
se bloquea si se perderían datos del nuevo apartado.

Siga docs/OPERACION_SERVIDOR.md. Use una base de pruebas separada, no la base
productiva para pytest. En un entorno de prueba:

    python -m compileall -q app migrations tests
    python -m flask --app run.py db heads
    python -m flask --app run.py db upgrade
    pytest -q tests/test_formulario_user.py tests/test_seguridad_inventario_09.py tests/test_soporte_tecnico.py tests/test_mantenimientos_control09.py

Verifique los cuatro PDF, 1 y 6 recursos, texto largo, impresión oficio real,
permisos, concurrencia, filtros, exportaciones y continuidad de módulos
existentes. No despliegue si alguna prueba falla o si las migraciones divergen.
En producción: respaldo verificado, git pull --ff-only de la rama aprobada,
migración y reinicio según el procedimiento institucional.
