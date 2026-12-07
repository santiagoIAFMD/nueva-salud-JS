from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from historia.models import ConsultaMedica
from pacientes.models import Paciente
from pacientes.views import _normalizar
from usuarios.models import Usuario

from .forms import AtencionEPSForm, FiltroRegistrosForm, PagoForm, RangoFechasForm, ResumenFinancieroForm
from .models import AtencionEPS, Pago
from .exportar import libro_a_respuesta, libro_informe_eps, libro_resumen_financiero
from .resumen import construir_resumen
from .permisos import rol_requerido
from .tarifas import cuota_moderadora, tarifa_consulta, valor_a_facturar_eps
from .templatetags.pesos import formato_pesos as _formato_pesos

solo_recepcion = rol_requerido(
    Usuario.Rol.RECEPCIONISTA,
    mensaje='Solo el personal de recepción puede acceder a facturación.',
)
solo_administrador = rol_requerido(
    Usuario.Rol.ADMINISTRADOR,
    mensaje='Solo el administrador puede consultar el resumen financiero.',
)
solo_medico = rol_requerido(
    Usuario.Rol.MEDICO,
    mensaje='Solo el personal médico puede consultar el informe de atenciones EPS.',
)

LIMITE_FILAS = 50


def _ya_facturada(consulta):
    return Pago.objects.filter(consulta=consulta).exists() or \
        AtencionEPS.objects.filter(consulta=consulta).exists()


@solo_recepcion
def menu_facturacion(request):
    """Menú del módulo de facturación (recepción)."""
    pendientes = ConsultaMedica.objects.filter(pago__isnull=True, atencion_eps__isnull=True).count()
    return render(request, 'facturacion/menu_facturacion.html', {'pendientes': pendientes})


@solo_recepcion
def consultas_pendientes(request):
    """
    Consultas médicas que todavía no tienen pago ni atención EPS registrada.
    Se puede buscar por número de documento o por nombre del paciente.
    """
    termino = request.GET.get('q', '').strip()
    consultas = ConsultaMedica.objects.filter(
        pago__isnull=True, atencion_eps__isnull=True,
    ).select_related('paciente', 'medico')

    if termino:
        palabras = _normalizar(termino).split()
        consultas = [
            c for c in consultas
            if all(
                palabra in _normalizar(
                    f'{c.paciente.numero_documento} {c.paciente.nombres} {c.paciente.apellidos}'
                )
                for palabra in palabras
            )
        ]
    else:
        consultas = list(consultas)

    total = len(consultas)
    return render(request, 'facturacion/consultas_pendientes.html', {
        'consultas': consultas[:LIMITE_FILAS],
        'total': total,
        'limite': LIMITE_FILAS,
        'termino': termino,
    })


@solo_recepcion
def registrar_pago(request, consulta_id):
    """RF-14: Registrar pago de una consulta realizada por un paciente particular."""
    consulta = get_object_or_404(
        ConsultaMedica.objects.select_related('paciente', 'medico'), pk=consulta_id,
    )
    paciente = consulta.paciente

    if _ya_facturada(consulta):
        messages.warning(request, 'Esta consulta ya tiene un pago o una atención registrada.')
        return redirect('consultas_pendientes')

    if paciente.tipo_afiliacion == Paciente.TipoAfiliacion.EPS:
        messages.warning(
            request,
            f'{paciente.nombre_completo} es paciente EPS: solo paga la cuota moderadora y el resto '
            'se factura a su EPS. Registra la atención EPS.',
        )
        return redirect('registrar_atencion_eps', consulta_id=consulta.pk)

    if request.method == 'POST':
        form = PagoForm(request.POST)
        if form.is_valid():
            pago = form.save(commit=False)
            pago.consulta = consulta
            pago.valor = tarifa_consulta()  # el paciente particular paga la tarifa completa
            pago.registrado_por = request.user
            try:
                with transaction.atomic():
                    pago.save()
            except IntegrityError:
                messages.warning(request, 'Esta consulta ya tiene un pago o una atención registrada.')
                return redirect('consultas_pendientes')
            messages.success(
                request,
                f'Pago {pago.numero} de {_formato_pesos(pago.valor)} registrado para '
                f'{paciente.nombre_completo}.',
            )
            return redirect('recibo_pago', pago_id=pago.pk)
    else:
        form = PagoForm()

    return render(request, 'facturacion/form_pago.html', {
        'form': form, 'consulta': consulta, 'paciente': paciente,
        'valor_a_cobrar': tarifa_consulta(),
    })


@solo_recepcion
def registrar_atencion_eps(request, consulta_id):
    """RF-15: Registrar la atención médica de un paciente remitido por una EPS."""
    consulta = get_object_or_404(
        ConsultaMedica.objects.select_related('paciente', 'medico'), pk=consulta_id,
    )
    paciente = consulta.paciente

    if _ya_facturada(consulta):
        messages.warning(request, 'Esta consulta ya tiene un pago o una atención registrada.')
        return redirect('consultas_pendientes')

    if paciente.tipo_afiliacion != Paciente.TipoAfiliacion.EPS:
        messages.warning(
            request,
            f'{paciente.nombre_completo} es paciente particular. Registra el pago de la consulta.',
        )
        return redirect('registrar_pago', consulta_id=consulta.pk)

    if request.method == 'POST':
        form = AtencionEPSForm(request.POST)
        if form.is_valid():
            atencion = form.save(commit=False)
            atencion.consulta = consulta
            atencion.eps = paciente.nombre_eps
            atencion.cuota_moderadora = cuota_moderadora()        # lo que paga el paciente
            atencion.valor_facturable = valor_a_facturar_eps()    # lo que paga la EPS
            if atencion.cuota_moderadora == 0:
                atencion.metodo_pago_cuota = ''
            atencion.registrado_por = request.user
            try:
                with transaction.atomic():
                    atencion.save()
            except IntegrityError:
                messages.warning(request, 'Esta consulta ya tiene un pago o una atención registrada.')
                return redirect('consultas_pendientes')
            messages.success(
                request,
                f'Atención {atencion.codigo} registrada para {paciente.nombre_completo} ({atencion.eps}). '
                f'Cuota moderadora cobrada al paciente: {_formato_pesos(atencion.cuota_moderadora)}. '
                f'Valor a facturar a la EPS: {_formato_pesos(atencion.valor_facturable)}.',
            )
            return redirect('recibo_atencion_eps', atencion_id=atencion.pk)
    else:
        form = AtencionEPSForm()

    return render(request, 'facturacion/form_atencion_eps.html', {
        'form': form, 'consulta': consulta, 'paciente': paciente,
        'cuota': cuota_moderadora(), 'valor_eps': valor_a_facturar_eps(),
        'tarifa': tarifa_consulta(),
    })


def _coincide_paciente(paciente, palabras):
    texto = _normalizar(f'{paciente.numero_documento} {paciente.nombres} {paciente.apellidos}')
    return all(palabra in texto for palabra in palabras)


@solo_recepcion
def registros_facturacion(request):
    """
    Pagos y atenciones EPS ya registrados, para verificar lo que se ha capturado.
    Se puede filtrar por paciente (documento o nombre) y por rango de fechas.
    """
    hay_filtros = any(request.GET.get(k, '').strip() for k in ('q', 'desde', 'hasta'))
    form = FiltroRegistrosForm(request.GET if hay_filtros else None)
    valido = form.is_valid() if hay_filtros else True
    filtros = form.cleaned_data if hay_filtros and valido else {}

    pagos = Pago.objects.select_related('consulta__paciente')
    atenciones = AtencionEPS.objects.select_related('consulta__paciente')
    if filtros.get('desde'):
        pagos = pagos.filter(fecha_registro__date__gte=filtros['desde'])
        atenciones = atenciones.filter(fecha_registro__date__gte=filtros['desde'])
    if filtros.get('hasta'):
        pagos = pagos.filter(fecha_registro__date__lte=filtros['hasta'])
        atenciones = atenciones.filter(fecha_registro__date__lte=filtros['hasta'])

    if not valido:
        pagos, atenciones = Pago.objects.none(), AtencionEPS.objects.none()

    pagos, atenciones = list(pagos), list(atenciones)
    if filtros.get('q'):
        palabras = _normalizar(filtros['q']).split()
        pagos = [p for p in pagos if _coincide_paciente(p.consulta.paciente, palabras)]
        atenciones = [a for a in atenciones if _coincide_paciente(a.consulta.paciente, palabras)]

    return render(request, 'facturacion/registros.html', {
        'form': form,
        'filtrado': bool(filtros),
        'pagos': pagos[:LIMITE_FILAS],
        'atenciones': atenciones[:LIMITE_FILAS],
        'total_pagos': len(pagos),
        'total_atenciones': len(atenciones),
        'limite': LIMITE_FILAS,
    })

def _filtros_a_url(**filtros):
    """Filtros ya validados como query string, para el botón de exportar a Excel."""
    from urllib.parse import urlencode
    return urlencode({k: v for k, v in filtros.items() if v not in (None, '')})


def _contexto_resumen(request):
    """Filtros y cálculos del resumen financiero; los usan la pantalla y la exportación a Excel."""
    hoy = timezone.localdate()
    if any(request.GET.get(k) for k in ('desde', 'hasta', 'tipo', 'metodo', 'medico')):
        form = ResumenFinancieroForm(request.GET)
    else:
        form = ResumenFinancieroForm({
            'desde': hoy.replace(day=1).isoformat(), 'hasta': hoy.isoformat(), 'tipo': 'TODOS',
        })

    contexto = {'form': form, 'consultado': False}
    if form.is_valid():
        d = form.cleaned_data
        tipo = d.get('tipo') or 'TODOS'
        medico_id = int(d['medico']) if d.get('medico') else None
        contexto.update(construir_resumen(d['desde'], d['hasta'], tipo, d.get('metodo') or '', medico_id))
        contexto.update({
            'consultado': True, 'desde': d['desde'], 'hasta': d['hasta'], 'tipo': tipo,
            'tipo_etiqueta': {'TODOS': 'Todos los pacientes', 'PARTICULAR': 'Solo particulares', 'EPS': 'Solo EPS'}.get(tipo, 'Todos'),
            'metodo_etiqueta': dict(form.fields['metodo'].choices).get(d.get('metodo') or '', 'Todos'),
            'medico_etiqueta': dict(form.fields['medico'].choices).get(d.get('medico') or '', 'Todos'),
            'generado_por': request.user, 'generado_en': timezone.now(),
            'qs': _filtros_a_url(
                desde=d['desde'].isoformat(), hasta=d['hasta'].isoformat(), tipo=tipo,
                metodo=d.get('metodo') or '', medico=d.get('medico') or '',
            ),
        })
    return contexto


@solo_administrador
def resumen_financiero(request):
    """
    RF-19: consolidado de ingresos en un rango de fechas, diferenciando particulares y
    facturables a EPS, con desglose por método de pago, EPS, médico y día, y detalle de cada cobro.
    """
    return render(request, 'facturacion/resumen_financiero.html', _contexto_resumen(request))


@solo_administrador
def exportar_resumen_excel(request):
    """Descarga en Excel el mismo resumen financiero que se ve en pantalla, con los filtros aplicados."""
    contexto = _contexto_resumen(request)
    if not contexto['consultado']:
        messages.error(request, 'Corrige los filtros del resumen antes de exportar a Excel.')
        return redirect('resumen_financiero')
    return libro_a_respuesta(
        libro_resumen_financiero(contexto),
        f'resumen_financiero_{contexto["desde"]:%Y-%m-%d}_a_{contexto["hasta"]:%Y-%m-%d}.xlsx',
    )


@solo_administrador
def detalle_pago_admin(request, pago_id):
    """Detalle completo de un pago particular, para el administrador (solo lectura)."""
    pago = get_object_or_404(
        Pago.objects.select_related('consulta__paciente', 'consulta__medico', 'registrado_por'), pk=pago_id)
    return render(request, 'facturacion/detalle_cobro_admin.html', {
        'obj': pago, 'es_eps': False, 'codigo': pago.numero, 'metodo': pago.metodo_pago,
        'metodo_txt': pago.get_metodo_pago_display(), 'valor': pago.valor,
    })


@solo_administrador
def detalle_atencion_eps_admin(request, atencion_id):
    """Detalle completo de una atención EPS, para el administrador (solo lectura)."""
    a = get_object_or_404(
        AtencionEPS.objects.select_related('consulta__paciente', 'consulta__medico', 'registrado_por'), pk=atencion_id)
    return render(request, 'facturacion/detalle_cobro_admin.html', {
        'obj': a, 'es_eps': True, 'codigo': a.codigo, 'metodo': a.metodo_pago_cuota,
        'metodo_txt': a.get_metodo_pago_cuota_display() if a.metodo_pago_cuota else 'Sin cobro',
        'valor': a.cuota_moderadora,
    })


@solo_recepcion
def recibo_pago(request, pago_id):
    """Recibo de pago de un paciente particular."""
    pago = get_object_or_404(
        Pago.objects.select_related('consulta__paciente', 'consulta__medico', 'registrado_por'),
        pk=pago_id,
    )
    return render(request, 'facturacion/recibo_pago.html', {'pago': pago})

@solo_recepcion
def recibo_atencion_eps(request, atencion_id):
    """Recibo de la cuota moderadora cobrada a un paciente EPS."""
    atencion = get_object_or_404(
        AtencionEPS.objects.select_related(
            'consulta__paciente', 'consulta__medico', 'registrado_por'
        ),
        pk=atencion_id,
    )
    return render(request, 'facturacion/recibo_atencion_eps.html', {'atencion': atencion})

def _contexto_informe_eps(request):
    """Filtros y filas del informe de atenciones EPS; los usan la pantalla y la exportación a Excel."""
    hoy = timezone.localdate()
    if request.GET.get('desde') or request.GET.get('hasta'):
        form = RangoFechasForm(request.GET)
    else:
        form = RangoFechasForm({
            'desde': hoy.replace(day=1).isoformat(),
            'hasta': hoy.isoformat(),
        })

    contexto = {
        'form': form,
        'consultado': False,
        'filas': [],
        'total': 0,
    }

    if form.is_valid():
        desde = form.cleaned_data['desde']
        hasta = form.cleaned_data['hasta']
        atenciones = (
            AtencionEPS.objects
            .filter(fecha_registro__date__gte=desde, fecha_registro__date__lte=hasta)
            .select_related('consulta__paciente', 'consulta__medico')
            .prefetch_related('consulta__enfermedades')
            .order_by('fecha_registro')
        )

        filas = []
        for a in atenciones:
            diagnosticos = ', '.join(
                e.nombre for e in a.consulta.enfermedades.all()
            ) or 'Sin diagnóstico registrado'
            filas.append({
                'fecha': a.fecha_registro,
                'paciente': a.consulta.paciente.nombre_completo,
                'documento': (
                    f'{a.consulta.paciente.get_tipo_documento_display()} '
                    f'{a.consulta.paciente.numero_documento}'
                ),
                'eps': a.eps,
                'diagnostico': diagnosticos,
                'codigo': a.codigo,
            })

        contexto.update({
            'consultado': True,
            'desde': desde,
            'hasta': hasta,
            'filas': filas,
            'total': len(filas),
            'qs': _filtros_a_url(desde=desde.isoformat(), hasta=hasta.isoformat()),
        })
    return contexto


@solo_medico
def informe_atenciones_eps(request):
    """
    Informe de atenciones a pacientes remitidos por EPS en un rango de fechas.
    Contiene: fecha, paciente, documento, EPS, diagnóstico y código de atención.
    """
    return render(request, 'facturacion/informe_atenciones_eps.html', _contexto_informe_eps(request))


@solo_medico
def exportar_informe_eps_excel(request):
    """Descarga en Excel el informe de atenciones EPS del rango de fechas elegido."""
    contexto = _contexto_informe_eps(request)
    if not contexto['consultado']:
        messages.error(request, 'Corrige las fechas del informe antes de exportar a Excel.')
        return redirect('informe_atenciones_eps')
    return libro_a_respuesta(
        libro_informe_eps(contexto),
        f'informe_atenciones_eps_{contexto["desde"]:%Y-%m-%d}_a_{contexto["hasta"]:%Y-%m-%d}.xlsx',
    )
