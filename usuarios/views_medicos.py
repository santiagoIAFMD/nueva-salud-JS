"""Módulo de administración: CRUD de médicos (RF-21 a RF-24). Solo para el administrador."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from facturacion.permisos import rol_requerido
from pacientes.views import _normalizar

from .forms import ActualizarMedicoForm, RegistrarMedicoForm
from .models import Usuario

solo_administrador = rol_requerido(
    Usuario.Rol.ADMINISTRADOR,
    mensaje='Solo el administrador puede gestionar los médicos.',
)

LIMITE = 50


def _medicos():
    return Usuario.objects.filter(rol=Usuario.Rol.MEDICO)


@solo_administrador
def registrar_medico(request):
    """RF-21: Registrar Usuario Nuevo (médico)."""
    if request.method == 'POST':
        form = RegistrarMedicoForm(request.POST)
        if form.is_valid():
            medico = form.guardar()
            messages.success(
                request,
                f'El médico {medico.get_full_name()} se registró correctamente. '
                f'Ya puede ingresar con el usuario «{medico.username}».',
            )
            return redirect('detalle_medico', pk=medico.pk)
    else:
        form = RegistrarMedicoForm()
    return render(request, 'usuarios/registrar_usuario.html', {'form': form})


@solo_administrador
def consultar_medicos(request):
    """RF-22: Consultar Usuario — por número de registro médico o nombre completo."""
    termino = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', 'TODOS')
    if estado not in ('TODOS', 'ACTIVOS', 'INACTIVOS'):
        estado = 'TODOS'

    medicos = _medicos().order_by('first_name', 'last_name')
    if estado == 'ACTIVOS':
        medicos = medicos.filter(is_active=True)
    elif estado == 'INACTIVOS':
        medicos = medicos.filter(is_active=False)

    total_general = medicos.count()
    if termino:
        # Cada palabra escrita debe aparecer en el registro médico o en el nombre (sin importar tildes).
        palabras = _normalizar(termino).split()
        resultado = []
        for m in medicos:
            texto = _normalizar(f'{m.registro_medico or ""} {m.first_name} {m.last_name}')
            if all(p in texto for p in palabras):
                resultado.append(m)
        medicos = resultado
    else:
        medicos = list(medicos)

    return render(request, 'usuarios/buscar_usuario.html', {
        'medicos': medicos[:LIMITE],
        'total': len(medicos),
        'limite': LIMITE,
        'termino': termino,
        'estado': estado,
        'total_general': total_general,
    })


@solo_administrador
def detalle_medico(request, pk):
    medico = get_object_or_404(_medicos(), pk=pk)
    return render(request, 'usuarios/detalle_usuario.html', {'medico': medico})


@solo_administrador
def actualizar_medico(request, pk):
    """RF-23: Actualizar Datos del Usuario."""
    medico = get_object_or_404(_medicos(), pk=pk)
    if request.method == 'POST':
        form = ActualizarMedicoForm(request.POST, medico=medico)
        if form.is_valid():
            form.guardar()
            messages.success(request, f'Los datos de {medico.get_full_name()} se actualizaron correctamente.')
            return redirect('detalle_medico', pk=medico.pk)
    else:
        form = ActualizarMedicoForm(medico=medico, initial={
            'nombre_completo': medico.get_full_name(),
            'especialidad': medico.especialidad,
            'telefono': medico.telefono,
            'email': medico.email,
        })
    return render(request, 'usuarios/actualizar_usuario.html', {'form': form, 'medico': medico})


@solo_administrador
def inactivar_medico(request, pk):
    """RF-24: Inactivar Usuario. Pide confirmación antes de inactivar; el inactivo no puede ingresar."""
    medico = get_object_or_404(_medicos(), pk=pk)
    if not medico.is_active:
        messages.info(request, f'{medico.get_full_name()} ya está inactivo.')
        return redirect('detalle_medico', pk=medico.pk)
    if request.method == 'POST':
        medico.is_active = False
        medico.save(update_fields=['is_active'])
        messages.success(
            request,
            f'El médico {medico.get_full_name()} fue inactivado y ya no puede ingresar al sistema. '
            'Su historial de consultas se conserva.',
        )
        return redirect('consultar_medicos')
    return render(request, 'usuarios/inactivar_usuario.html', {'medico': medico})


@solo_administrador
def reactivar_medico(request, pk):
    """Complemento de RF-24: permite volver a activar a un médico inactivado por error."""
    medico = get_object_or_404(_medicos(), pk=pk)
    if request.method == 'POST' and not medico.is_active:
        medico.is_active = True
        medico.save(update_fields=['is_active'])
        messages.success(request, f'El médico {medico.get_full_name()} fue reactivado.')
    return redirect('detalle_medico', pk=medico.pk)
