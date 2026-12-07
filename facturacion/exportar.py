"""Exportación a Excel (.xlsx) del resumen financiero y del informe de atenciones EPS."""
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

TIPO_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
FORMATO_PESOS = '"$"#,##0'
FORMATO_FECHA_HORA = 'dd/mm/yyyy hh:mm'
FORMATO_FECHA = 'dd/mm/yyyy'

COLOR_ENCABEZADO = '0F766E'   # verde azulado del sistema
COLOR_TOTAL = 'E6F4F1'
BORDE = Border(*(Side(style='thin', color='BFC9C7'),) * 4)


def _naive(fecha):
    """Excel no admite fechas con zona horaria: se pasa a la hora local de Colombia."""
    return timezone.localtime(fecha).replace(tzinfo=None) if timezone.is_aware(fecha) else fecha


def _poner(ws, fila, columna, valor, formato=None, negrita=False):
    """
    Escribe un valor en una celda. Los textos siempre se guardan como texto: si un campo digitado por un
    usuario empieza por «=» (por ejemplo una observación), Excel no lo debe interpretar como fórmula.
    """
    if hasattr(valor, 'as_tuple'):          # Decimal
        valor = int(valor) if valor == int(valor) else float(valor)
    celda = ws.cell(row=fila, column=columna, value=valor)
    if isinstance(valor, str):
        celda.data_type = 's'
    if formato:
        celda.number_format = formato
    if negrita:
        celda.font = Font(bold=True)
    return celda


def _titulo(ws, titulo, lineas):
    _poner(ws, 1, 1, titulo).font = Font(bold=True, size=14, color=COLOR_ENCABEZADO)
    fila = 2
    for linea in lineas:
        _poner(ws, fila, 1, linea).font = Font(color='555555')
        fila += 1
    return fila + 1


def _tabla(ws, fila, encabezados, filas, formatos=(), total=None):
    """
    Escribe una tabla con encabezado. `formatos` es un formato de número por columna (o None) y `total` una fila
    final de totales (lista con None donde no aplica). Devuelve la siguiente fila libre.
    """
    for c, texto in enumerate(encabezados, 1):
        celda = _poner(ws, fila, c, texto)
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor=COLOR_ENCABEZADO)
        celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        celda.border = BORDE
    primera = fila + 1
    fila = primera
    for datos in filas:
        for c, valor in enumerate(datos, 1):
            formato = formatos[c - 1] if c - 1 < len(formatos) else None
            celda = _poner(ws, fila, c, valor, formato)
            celda.border = BORDE
            celda.alignment = Alignment(vertical='top', wrap_text=isinstance(valor, str))
        fila += 1
    if total:
        for c, valor in enumerate(total, 1):
            formato = formatos[c - 1] if c - 1 < len(formatos) else None
            celda = _poner(ws, fila, c, valor, formato, negrita=True)
            celda.fill = PatternFill('solid', fgColor=COLOR_TOTAL)
            celda.border = BORDE
        fila += 1
    ws.freeze_panes = ws.cell(row=primera, column=1) if primera > 3 and not ws.freeze_panes else ws.freeze_panes
    return fila + 1


def _ajustar_columnas(ws, maximo=48):
    anchos = {}
    for fila in ws.iter_rows():
        for celda in fila:
            if celda.value is None or celda.row <= 2 and celda.column == 1:
                continue
            largo = len(str(celda.value)) if not isinstance(celda.value, (int, float)) else 14
            anchos[celda.column] = max(anchos.get(celda.column, 10), min(largo + 2, maximo))
    for columna, ancho in anchos.items():
        ws.column_dimensions[get_column_letter(columna)].width = ancho


def libro_a_respuesta(libro, nombre_archivo):
    respuesta = HttpResponse(content_type=TIPO_XLSX)
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    libro.save(respuesta)
    return respuesta


def libro_resumen_financiero(c):
    """Libro con el resumen (totales), los desgloses y el detalle de cada cobro."""
    wb = Workbook()
    periodo = f'Período: {c["desde"]:%d/%m/%Y} al {c["hasta"]:%d/%m/%Y}'
    filtros = (f'Pacientes: {c["tipo_etiqueta"]} · Método de pago: {c["metodo_etiqueta"]} · '
               f'Médico: {c["medico_etiqueta"]}')
    generado = (f'Generado por {c["generado_por"].get_full_name() or c["generado_por"].username} '
                f'el {timezone.localtime(c["generado_en"]):%d/%m/%Y %H:%M}')

    # Hoja 1: totales
    ws = wb.active
    ws.title = 'Resumen'
    fila = _titulo(ws, 'Nueva Salud JS — Resumen financiero', [periodo, filtros, generado])
    _tabla(ws, fila, ['Concepto', 'Valor'], [
        ['Total de ingresos', c['total_ingresos']],
        ['Cobrado en recepción (particulares + cuotas EPS)', c['total_cobrado']],
        ['   Consultas particulares', c['total_particulares']],
        ['   Cuotas moderadoras cobradas (EPS)', c['total_cuotas_eps']],
        ['Facturable a EPS', c['total_eps']],
        ['Promedio por atención', c['promedio_consulta']],
        ['Efectivo que debe haber en caja', c['efectivo_total']],
    ], formatos=(None, FORMATO_PESOS))
    fila = ws.max_row + 2
    _tabla(ws, fila, ['Cantidad', 'Atenciones'], [
        ['Total de atenciones', c['n_total']],
        ['Particulares', c['n_particulares']],
        ['EPS', c['n_eps']],
        ['Atenciones EPS sin número de radicado', c['eps_sin_radicar']],
    ])
    _ajustar_columnas(ws)
    ws.column_dimensions['A'].width = 52

    # Hoja 2: por método de pago
    ws = wb.create_sheet('Por método de pago')
    fila = _titulo(ws, 'Recaudo por método de pago', [periodo, filtros])
    _tabla(ws, fila, ['Método de pago', 'Cobros', 'Total cobrado', '% del recaudo'],
           [[m['nombre'], m['cantidad'], m['total'], m['porcentaje'] / 100] for m in c['por_metodo']],
           formatos=(None, None, FORMATO_PESOS, '0%'),
           total=['Total', sum(m['cantidad'] for m in c['por_metodo']), c['total_cobrado'], None])
    _ajustar_columnas(ws)

    # Hoja 3: por EPS
    ws = wb.create_sheet('Por EPS')
    fila = _titulo(ws, 'Por cobrar a las EPS', [periodo, filtros])
    _tabla(ws, fila, ['EPS', 'Atenciones', 'Cuotas cobradas', 'A facturar a la EPS', 'Sin radicar'],
           [[e['eps'], e['atenciones'], e['cuotas'], e['facturable'], e['sin_radicar']] for e in c['por_eps']],
           formatos=(None, None, FORMATO_PESOS, FORMATO_PESOS, None),
           total=['Total', sum(e['atenciones'] for e in c['por_eps']), sum(e['cuotas'] for e in c['por_eps']),
                  sum(e['facturable'] for e in c['por_eps']), sum(e['sin_radicar'] for e in c['por_eps'])])
    _ajustar_columnas(ws)

    # Hoja 4: por médico
    ws = wb.create_sheet('Por médico')
    fila = _titulo(ws, 'Ingresos por médico', [periodo, filtros])
    _tabla(ws, fila, ['Médico', 'Consultas', 'Particulares', 'EPS', 'Ingresos'],
           [[m['medico'], m['consultas'], m['particulares'], m['eps'], m['ingresos']] for m in c['por_medico']],
           formatos=(None, None, None, None, FORMATO_PESOS),
           total=['Total', sum(m['consultas'] for m in c['por_medico']), sum(m['particulares'] for m in c['por_medico']),
                  sum(m['eps'] for m in c['por_medico']), sum(m['ingresos'] for m in c['por_medico'])])
    _ajustar_columnas(ws)

    # Hoja 5: por día
    ws = wb.create_sheet('Por día')
    fila = _titulo(ws, 'Ingresos por día', [periodo, filtros])
    _tabla(ws, fila, ['Fecha', 'Atenciones', 'Cobrado en recepción', 'Facturable a EPS', 'Total del día'],
           [[d['fecha'], d['consultas'], d['cobrado'], d['a_eps'], d['total']] for d in c['por_dia']],
           formatos=(FORMATO_FECHA, None, FORMATO_PESOS, FORMATO_PESOS, FORMATO_PESOS),
           total=['Total', c['n_total'], c['total_cobrado'], c['total_eps'], c['total_ingresos']])
    _ajustar_columnas(ws)

    # Hoja 6: detalle de cada cobro
    ws = wb.create_sheet('Detalle de cobros')
    fila = _titulo(ws, 'Detalle de cobros', [periodo, filtros, generado])
    encabezados = ['Código', 'Fecha', 'Paciente', 'Documento', 'Médico', 'Tipo', 'EPS', 'Método de pago',
                   'Datos del pago', 'Cobrado en recepción', 'Facturable a EPS', 'Autorización / radicado',
                   'Registrado por', 'Observaciones']
    filas = [[
        f['codigo'], _naive(f['fecha']), f['paciente'], f['documento'], f['medico'], f['tipo'], f['eps'] or '—',
        f['metodo_txt'], f['detalle_metodo'] or '—', f['valor'], f['a_eps'],
        f['referencia_eps'] or ('Sin radicar' if f['tipo'] == 'EPS' else '—'), f['registrado_por'],
        f['observaciones'] or '',
    ] for f in c['filas']]
    formatos = (None, FORMATO_FECHA_HORA, None, None, None, None, None, None, None, FORMATO_PESOS, FORMATO_PESOS)
    _tabla(ws, fila, encabezados, filas, formatos=formatos,
           total=['Totales'] + [None] * 8 + [c['total_cobrado'], c['total_eps']] + [None] * 3)
    ws.auto_filter.ref = f'A{fila}:{get_column_letter(len(encabezados))}{fila + len(filas)}'
    _ajustar_columnas(ws)
    return wb


def libro_informe_eps(c):
    """Libro con el informe de atenciones EPS: fecha, paciente, documento, EPS, diagnóstico y código."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Atenciones EPS'
    fila = _titulo(ws, 'Nueva Salud JS — Informe de atenciones EPS', [
        f'Período: {c["desde"]:%d/%m/%Y} al {c["hasta"]:%d/%m/%Y}',
        f'Total de atenciones: {c["total"]}',
    ])
    filas = [[_naive(f['fecha']), f['paciente'], f['documento'], f['eps'], f['diagnostico'], f['codigo']]
             for f in c['filas']]
    _tabla(ws, fila, ['Fecha de atención', 'Paciente', 'Documento', 'EPS', 'Diagnóstico', 'Código de atención'],
           filas, formatos=(FORMATO_FECHA_HORA,))
    if filas:
        ws.auto_filter.ref = f'A{fila}:F{fila + len(filas)}'
    _ajustar_columnas(ws)
    return wb
