import re

from django.db import migrations

from catalogos.datos_iniciales import MEDICAMENTOS

# Palabras que describen la forma del medicamento, no el principio activo.
SUFIJOS = (' antiagregante', ' suspensión', ' jarabe', ' nasal', ' oftálmico')
UNIDADES = re.compile(r'(mg/5 mL|mg/mL|mcg|mg|UI|%|mL|g)\b|(%)')


def principio_desde_nombre(nombre):
    for sufijo in SUFIJOS:
        if nombre.endswith(sufijo):
            return nombre[: -len(sufijo)]
    return nombre


def unidad_desde_presentacion(presentacion):
    """'Tableta 500 mg' -> 'mg'; 'Jarabe 150 mg/5 mL' -> 'mg/5 mL'; 'Inhalador' -> ''."""
    if not re.search(r'\d', presentacion):
        return ''
    for unidad in ('mg/5 mL', 'mg/mL', 'mcg', 'mg', 'UI', '%', 'mL', 'g'):
        if re.search(r'\d\s*' + re.escape(unidad) + r'(?![A-Za-z])', presentacion):
            return unidad
    return ''


def completar(apps, schema_editor):
    """
    Completa los medicamentos que ya existían (cargados en la migración 0002 o por el administrador
    de Django): código ATC, principio activo y unidad de medida. Solo rellena lo que esté vacío.
    """
    Medicamento = apps.get_model('catalogos', 'Medicamento')
    codigos = {nombre: codigo for codigo, nombre, _ in MEDICAMENTOS}
    for m in Medicamento.objects.all():
        cambios = []
        if not m.codigo and m.nombre in codigos:
            m.codigo = codigos[m.nombre]
            cambios.append('codigo')
        if not m.principio_activo:
            m.principio_activo = principio_desde_nombre(m.nombre)
            cambios.append('principio_activo')
        if not m.unidad_medida:
            m.unidad_medida = unidad_desde_presentacion(m.presentacion)
            cambios.append('unidad_medida')
        if cambios:
            m.save(update_fields=cambios)


class Migration(migrations.Migration):

    dependencies = [
        ('catalogos', '0004_medicamento_principio_activo_unidad'),
    ]

    operations = [
        migrations.RunPython(completar, migrations.RunPython.noop),
    ]
