/* La interfaz facilita la captura; la autoridad sobre datos y permisos es el servidor. */
(() => {
  const f = document.getElementById('user-form');
  if (!f) return;
  const selector = f.elements.personal_id;
  const guardar = document.getElementById('user-guardar');
  const aviso = document.getElementById('user-aviso');
  const nombres = document.getElementById('user-nombres');
  const ficha = document.getElementById('user-ficha');
  const tarjetas = [...f.querySelectorAll('[data-recurso]')];
  const contador = document.getElementById('user-contador');
  const campos = ['nombre','apellido','cui','puesto','jefe_inmediato','puesto_jefe_inmediato','coordinacion','activo'];
  let carga = 0, esperando = false, fallo = false;
  const valor = (nombre, contenido) => { f.elements[nombre].value = contenido ?? ''; };
  function refrescar() {
    let n = 0;
    tarjetas.forEach(t => {
      const check = t.querySelector('input[type=checkbox]');
      const detalles = t.querySelector('.user-detalles');
      detalles.hidden = !check.checked;
      detalles.querySelectorAll('input').forEach(x => { x.disabled = !check.checked; });
      t.classList.toggle('is-selected', check.checked);
      if(check.checked) n++;
    });
    contador.textContent = n + ' de 6 recursos seleccionados. Solo estos se imprimirán.';
    guardar.disabled = esperando || fallo || !selector.value || n === 0;
  }
  function visible() {
    const nuevo = selector.value === 'nuevo';
    ficha.hidden = !selector.value;
    nombres.hidden = !nuevo;
    ['nombre','apellido'].forEach(c => { f.elements[c].required = nuevo; f.elements[c].disabled = !nuevo; });
  }
  function limpiarRecursos() {
    tarjetas.forEach(t => {
      const c = t.dataset.recurso;
      t.querySelector('input[type=checkbox]').checked = false;
      valor('cuenta_'+c,''); valor('perfil_'+c,'');
      t.querySelector('.user-acceso-actual').textContent = '';
    });
  }
  async function cambiar() {
    const actual = ++carga;
    fallo = false; esperando = false;
    visible();
    campos.forEach(c => valor(c,c==='activo'?'si':''));
    limpiarRecursos();
    if(!selector.value || selector.value==='nuevo'){
      aviso.textContent = selector.value ? 'Se creará una persona nueva en PERSONAL UCT.' : '';
      refrescar(); return;
    }
    aviso.textContent = 'Consultando PERSONAL UCT…';
    esperando = true; refrescar();
    try {
      const url = f.dataset.personalUrl.replace(/\/0\/datos$/, '/'+encodeURIComponent(selector.value)+'/datos');
      const res = await fetch(url,{headers:{'Accept':'application/json'},cache:'no-store'});
      if(!res.ok) throw new Error('No se pudo consultar');
      const d = await res.json();
      if(actual!==carga) return;
      campos.forEach(c=>valor(c,c==='activo'?(d[c]?'si':'no'):d[c]));
      tarjetas.forEach(t=>{
        const c=t.dataset.recurso, a=d.accesos[c];
        if(a){
          valor('cuenta_'+c,a.cuenta); valor('perfil_'+c,a.perfil);
          t.querySelector('.user-acceso-actual').textContent=a.activo?'Acceso activo documentado':'Acceso inactivo documentado';
        }
      });
      aviso.textContent = 'Datos recuperados. Complete o actualice los campos; seleccione los recursos de esta gestión.';
    } catch(error) {
      if(actual!==carga) return;
      fallo = true;
      aviso.textContent = 'No se pudo recuperar el registro. Vuelva a seleccionar la persona.';
    } finally {
      if(actual===carga){esperando=false;refrescar();}
    }
  }
  selector.addEventListener('change',cambiar);
  tarjetas.forEach(t=>t.querySelector('input[type=checkbox]').addEventListener('change',refrescar));
  if(f.dataset.post==='si'){visible();refrescar();}else{visible();refrescar();}
  f.addEventListener('submit',e=>{ if(esperando||fallo||!selector.value||!tarjetas.some(t=>t.querySelector('input[type=checkbox]').checked)){ e.preventDefault(); aviso.textContent='Complete los datos y seleccione al menos un recurso.'; } });
})();
