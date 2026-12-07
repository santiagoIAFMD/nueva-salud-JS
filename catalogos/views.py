"""Catálogos de medicamentos (RF-29, RF-30) y enfermedades. Registrar: administrador. Consultar: médico y administrador."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect, render

from facturacion.permisos import rol_requerido
from pacientes.views import _normalizar
from usuarios.models import Usuario

from .forms import EnfermedadForm, MedicamentoForm
from .models import Enfermedad, Medicamento

solo_administrador = rol_requerido(
    Usuario.Rol.ADMINISTRADOR, mensaje='Solo el administrador puede registrar medicamentos y enfermedades.',
)
medico_o_administrador = rol_requerido(
    Usuario.Rol.MEDICO, Usuario.Rol.ADMINISTRADOR,
    mensaje='Solo el médico o el administrador pueden consultar los catálogos.',
)

POR_PAGINA = 20


def _filtrar(objetos, termino, textos):
    """Deja los objetos cuyo texto contiene todas las palabras buscadas, sin importar tildes ni mayúsculas."""
    palabras = _normalizar(termino).split()
    if not palabras:
        return list(objetos)
    return [o for o in objetos if all(p in _normalizar(' '.join(textos(o))) for p in palabras)]


def _pagina(request, lista):
    return Paginator(lista, POR_PAGINA).get_page(request.GET.get('pagina'))


def _consulta_sin_pagina(request):
    """Query string con los filtros actuales, para conservarlos al cambiar de página."""
    datos = request.GET.copy()
    datos.pop('pagina', None)
    return datos.urlencode()


@medico_o_administrador
def listado_medicamentos(request):
    """RF-30: listado de medicamentos, buscando por nombre o principio activo."""
    termino = request.GET.get('q', '').strip()
    medicamentos = Medicamento.objects.all()
    if not request.user.es_administrador:
        medicamentos = medicamentos.filter(activo=True)  # el médico solo ve los que puede recetar
    medicamentos = _filtrar(
        medicamentos.order_by('nombre'), termino,
        lambda m: (m.nombre, m.principio_activo, m.codigo),
    )
    pagina = _pagina(request, medicamentos)
    return render(request, 'catalogos/medicamentos_listado.html', {
        'pagina': pagina, 'total': len(medicamentos), 'termino': termino,
        'qs': _consulta_sin_pagina(request),
    })


@solo_administrador
def registrar_medicamento(request):
    """RF-29: registrar un medicamento nuevo (no se permiten dos con el mismo nombre)."""
    if request.method == 'POST':
        form = MedicamentoForm(request.POST)
        if form.is_valid():
            medicamento = form.save()
            messages.success(request, f'El medicamento «{medicamento.nombre}» se registró correctamente.')
            return redirect('listado_medicamentos')
    else:
        form = MedicamentoForm()
    return render(request, 'catalogos/medicamento_form.html', {'form': form})


@medico_o_administrador
def listado_enfermedades(request):
    """Listado de enfermedades (diagnósticos CIE-10), buscando por código o nombre."""
    termino = request.GET.get('q', '').strip()
    enfermedades = Enfermedad.objects.all()
    if not request.user.es_administrador:
        enfermedades = enfermedades.filter(activo=True)
    enfermedades = _filtrar(enfermedades.order_by('nombre'), termino, lambda e: (e.codigo, e.nombre))
    pagina = _pagina(request, enfermedades)
    return render(request, 'catalogos/enfermedades_listado.html', {
        'pagina': pagina, 'total': len(enfermedades), 'termino': termino,
        'qs': _consulta_sin_pagina(request),
    })


@solo_administrador
def registrar_enfermedad(request):
    if request.method == 'POST':
        form = EnfermedadForm(request.POST)
        if form.is_valid():
            enfermedad = form.save()
            messages.success(request, f'La enfermedad «{enfermedad}» se registró correctamente.')
            return redirect('listado_enfermedades')
    else:
        form = EnfermedadForm()
    return render(request, 'catalogos/enfermedad_form.html', {'form': form})
