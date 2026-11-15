"""Cálculos del resumen financiero del administrador (RF-19): movimientos, totales y desgloses."""
from collections import OrderedDict

from .models import AtencionEPS, Pago

METODOS = OrderedDict([
    ('EFECTIVO', 'Efectivo'),
    ('TARJETA', 'Tarjeta'),
    ('TRANSFERENCIA', 'Transferencia'),
])


def detalle_metodo(o, metodo):
    """Texto corto con los datos del recaudo según el método (tarjeta, transferencia o efectivo)."""
    if metodo == 'TARJETA':
        partes = [o.get_tipo_tarjeta_display(), o.get_franquicia_display()]
        txt = ' '.join(p for p in partes if p)
        if o.ultimos_digitos:
            txt += f' ····{o.ultimos_digitos}'
        if o.numero_aprobacion:
            txt += f' · Aprob. {o.numero_aprobacion}'
        return txt.strip()
    if metodo == 'TRANSFERENCIA':
        txt = o.get_entidad_transferencia_display()
        if o.referencia_transferencia:
            txt += f' · Ref. {o.referencia_transferencia}'
        return txt
    if metodo == 'EFECTIVO':
        return f'Recibido ${int(o.valor_recibido or 0):,} · Devuelto ${int(o.valor_devuelto or 0):,}'.replace(',', '.')
    return ''


def _mov_pago(p):
    c = p.consulta
    return {
        'tipo': 'Particular', 'codigo': p.numero, 'fecha': p.fecha_registro,
        'paciente': c.paciente.nombre_completo, 'documento': c.paciente.numero_documento,
        'medico': c.medico.get_full_name() or c.medico.username, 'medico_id': c.medico_id,
        'eps': '', 'metodo': p.metodo_pago, 'metodo_txt': p.get_metodo_pago_display(),
        'detalle_metodo': detalle_metodo(p, p.metodo_pago),
        'valor': p.valor, 'a_eps': 0, 'referencia_eps': '',
        'sin_radicar': False,
        'registrado_por': p.registrado_por.get_full_name() or p.registrado_por.username,
        'observaciones': p.observaciones, 'pk': p.pk,
        'url_detalle': ('detalle_pago_admin', p.pk),
    }


def _mov_eps(a):
    c = a.consulta
    return {
        'tipo': 'EPS', 'codigo': a.codigo, 'fecha': a.fecha_registro,
        'paciente': c.paciente.nombre_completo, 'documento': c.paciente.numero_documento,
        'medico': c.medico.get_full_name() or c.medico.username, 'medico_id': c.medico_id,
        'eps': a.eps, 'metodo': a.metodo_pago_cuota,
        'metodo_txt': a.get_metodo_pago_cuota_display() if a.metodo_pago_cuota else 'Sin cobro',
        'detalle_metodo': detalle_metodo(a, a.metodo_pago_cuota),
        'valor': a.cuota_moderadora, 'a_eps': a.valor_facturable,
        'referencia_eps': a.numero_radicado or a.numero_autorizacion,
        'sin_radicar': not a.numero_radicado,
        'registrado_por': a.registrado_por.get_full_name() or a.registrado_por.username,
        'observaciones': a.observaciones, 'pk': a.pk,
        'url_detalle': ('detalle_atencion_eps_admin', a.pk),
    }


def construir_resumen(desde, hasta, tipo='TODOS', metodo='', medico_id=None):
    """Devuelve el contexto completo del resumen para el rango y filtros dados."""
    pagos = Pago.objects.filter(
        fecha_registro__date__gte=desde, fecha_registro__date__lte=hasta,
    ).select_related('consulta__paciente', 'consulta__medico', 'registrado_por')
    atenciones = AtencionEPS.objects.filter(
        fecha_registro__date__gte=desde, fecha_registro__date__lte=hasta,
    ).select_related('consulta__paciente', 'consulta__medico', 'registrado_por')

    if medico_id:
        pagos = pagos.filter(consulta__medico_id=medico_id)
        atenciones = atenciones.filter(consulta__medico_id=medico_id)
    if metodo:
        pagos = pagos.filter(metodo_pago=metodo)
        atenciones = atenciones.filter(metodo_pago_cuota=metodo)
    if tipo == 'PARTICULAR':
        atenciones = atenciones.none()
    elif tipo == 'EPS':
        pagos = pagos.none()

    filas = [_mov_pago(p) for p in pagos] + [_mov_eps(a) for a in atenciones]
    filas.sort(key=lambda f: f['fecha'])

    n_part = sum(1 for f in filas if f['tipo'] == 'Particular')
    n_eps = len(filas) - n_part
    total_part = sum((f['valor'] for f in filas if f['tipo'] == 'Particular'), 0)
    total_cuotas = sum((f['valor'] for f in filas if f['tipo'] == 'EPS'), 0)
    total_cobrado = total_part + total_cuotas
    total_eps = sum((f['a_eps'] for f in filas), 0)
    total_ingresos = total_cobrado + total_eps

    # Por método de pago (solo lo cobrado en recepción).
    por_metodo = []
    for clave, nombre in METODOS.items():
        sub = [f for f in filas if f['metodo'] == clave]
        total = sum((f['valor'] for f in sub), 0)
        por_metodo.append({
            'nombre': nombre, 'cantidad': len(sub), 'total': total,
            'porcentaje': round(total * 100 / total_cobrado) if total_cobrado else 0,
        })
    sin_cobro = [f for f in filas if not f['metodo']]

    # Caja de efectivo: lo que realmente queda en caja = recibido - devuelto = valor cobrado.
    efectivo = [f for f in filas if f['metodo'] == 'EFECTIVO']
    efectivo_total = sum((f['valor'] for f in efectivo), 0)

    # Por EPS (lo que se debe cobrar a cada una).
    eps_dict = OrderedDict()
    for f in filas:
        if f['tipo'] != 'EPS':
            continue
        e = eps_dict.setdefault(f['eps'], {'eps': f['eps'], 'atenciones': 0, 'cuotas': 0, 'facturable': 0, 'sin_radicar': 0})
        e['atenciones'] += 1
        e['cuotas'] += f['valor']
        e['facturable'] += f['a_eps']
        e['sin_radicar'] += 1 if f['sin_radicar'] else 0
    por_eps = sorted(eps_dict.values(), key=lambda e: -e['facturable'])

    # Por médico.
    med_dict = OrderedDict()
    for f in filas:
        m = med_dict.setdefault(f['medico_id'], {'medico': f['medico'], 'consultas': 0, 'particulares': 0, 'eps': 0, 'ingresos': 0})
        m['consultas'] += 1
        m['particulares' if f['tipo'] == 'Particular' else 'eps'] += 1
        m['ingresos'] += f['valor'] + f['a_eps']
    por_medico = sorted(med_dict.values(), key=lambda m: -m['ingresos'])

    # Por día.
    dia_dict = OrderedDict()
    for f in filas:
        d = dia_dict.setdefault(f['fecha'].astimezone().date(), {'consultas': 0, 'cobrado': 0, 'a_eps': 0})
        d['consultas'] += 1
        d['cobrado'] += f['valor']
        d['a_eps'] += f['a_eps']
    mayor = max((d['cobrado'] + d['a_eps'] for d in dia_dict.values()), default=0)
    por_dia = [
        {'fecha': k, **v, 'total': v['cobrado'] + v['a_eps'],
         'ancho': round((v['cobrado'] + v['a_eps']) * 100 / mayor) if mayor else 0}
        for k, v in dia_dict.items()
    ]

    n = len(filas)
    return {
        'filas': filas, 'n_total': n, 'n_particulares': n_part, 'n_eps': n_eps,
        'total_particulares': total_part, 'total_cuotas_eps': total_cuotas,
        'total_cobrado': total_cobrado, 'total_eps': total_eps, 'total_ingresos': total_ingresos,
        'promedio_consulta': round(total_ingresos / n) if n else 0,
        'por_metodo': por_metodo, 'n_sin_cobro': len(sin_cobro),
        'efectivo_total': efectivo_total, 'efectivo_n': len(efectivo),
        'por_eps': por_eps, 'por_medico': por_medico, 'por_dia': por_dia,
        'eps_sin_radicar': sum(1 for f in filas if f['sin_radicar']),
    }
