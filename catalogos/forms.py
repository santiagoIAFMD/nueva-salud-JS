import re

from django import forms
from django.core.exceptions import ValidationError

from pacientes.forms import ResaltarErroresMixin
from pacientes.views import _normalizar

from .models import Enfermedad, Medicamento

# Letras (con tildes), números, espacios y los signos habituales en nombres de medicamentos y diagnósticos.
REGEX_TEXTO = re.compile(r'^[\wÀ-ÿ][\wÀ-ÿ\s+\-/.,()%]*$')
REGEX_CIE10 = re.compile(r'^[A-Z]\d{2}(\.\d{1,2})?$')
REGEX_ATC = re.compile(r'^[A-Z]\d{2}[A-Z]{2}\d{2}$')

UNIDADES_MEDIDA = [
    ('mg', 'mg (miligramos)'),
    ('mcg', 'mcg (microgramos)'),
    ('g', 'g (gramos)'),
    ('mL', 'mL (mililitros)'),
    ('mg/mL', 'mg/mL'),
    ('mg/5 mL', 'mg/5 mL'),
    ('UI', 'UI (unidades internacionales)'),
    ('%', '% (porcentaje)'),
    ('Dosis', 'Dosis / unidad'),
]


def _limpiar(texto):
    return ' '.join(texto.split())


class MedicamentoForm(ResaltarErroresMixin, forms.ModelForm):
    """RF-29: Registrar medicamento nuevo (nombre, principio activo, presentación y unidad de medida)."""

    unidad_medida = forms.ChoiceField(
        label='Unidad de medida',
        choices=[('', 'Selecciona una unidad...')] + UNIDADES_MEDIDA,
        widget=forms.Select(attrs={
            'class': 'form-select',
            'data-msg-requerido': 'Selecciona la unidad de medida.',
        }),
        error_messages={
            'required': 'Selecciona la unidad de medida.',
            'invalid_choice': 'Elige una unidad de medida de la lista.',
        },
    )

    class Meta:
        model = Medicamento
        fields = ['nombre', 'principio_activo', 'presentacion', 'unidad_medida', 'codigo']
        labels = {'codigo': 'Código ATC'}
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 200, 'placeholder': 'Ej: Naproxeno',
                'data-msg-requerido': 'Ingresa el nombre del medicamento.',
            }),
            'principio_activo': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 200, 'placeholder': 'Ej: Naproxeno sódico',
                'data-msg-requerido': 'Ingresa el principio activo.',
            }),
            'presentacion': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 100, 'placeholder': 'Ej: Tableta 500 mg',
                'data-msg-requerido': 'Ingresa la presentación del medicamento.',
            }),
            'codigo': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 7, 'placeholder': 'Ej: M01AE02',
                'style': 'text-transform: uppercase;',
            }),
        }
        error_messages = {
            'nombre': {'required': 'Ingresa el nombre del medicamento.'},
            'principio_activo': {'required': 'Ingresa el principio activo.'},
            'presentacion': {'required': 'Ingresa la presentación del medicamento.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ('nombre', 'principio_activo', 'presentacion'):
            self.fields[nombre].required = True
        self.fields['codigo'].required = False
        self.fields['presentacion'].help_text = 'Forma y concentración. Ej: Tableta 500 mg, Jarabe 150 mg/5 mL.'
        self.fields['codigo'].help_text = 'Opcional. Código ATC de la OMS, 7 caracteres.'

    def _texto(self, campo, etiqueta):
        valor = _limpiar(self.cleaned_data.get(campo, ''))
        if not valor:
            raise ValidationError(f'Ingresa {etiqueta}.')
        if not REGEX_TEXTO.match(valor):
            raise ValidationError('Solo se permiten letras, números, espacios y los signos + - / . , ( ) %')
        return valor

    def clean_nombre(self):
        nombre = self._texto('nombre', 'el nombre del medicamento')
        if len(nombre) < 2:
            raise ValidationError('El nombre debe tener al menos 2 caracteres.')
        clave = _normalizar(nombre)
        for existente in Medicamento.objects.values_list('nombre', flat=True):
            if _normalizar(existente) == clave:
                raise ValidationError('Ya existe un medicamento registrado con este nombre.')
        return nombre

    def clean_principio_activo(self):
        return self._texto('principio_activo', 'el principio activo')

    def clean_presentacion(self):
        return self._texto('presentacion', 'la presentación del medicamento')

    def clean_codigo(self):
        codigo = self.cleaned_data.get('codigo', '').strip().upper()
        if codigo and not REGEX_ATC.match(codigo):
            raise ValidationError('El código ATC debe tener 7 caracteres, por ejemplo M01AE02.')
        return codigo


class EnfermedadForm(ResaltarErroresMixin, forms.ModelForm):
    """Mejora: el administrador registra enfermedades (diagnósticos CIE-10) nuevas."""

    class Meta:
        model = Enfermedad
        fields = ['codigo', 'nombre']
        labels = {'codigo': 'Código CIE-10', 'nombre': 'Nombre de la enfermedad'}
        widgets = {
            'codigo': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 6, 'placeholder': 'Ej: J11.1',
                'style': 'text-transform: uppercase;',
                'data-msg-requerido': 'Ingresa el código CIE-10.',
            }),
            'nombre': forms.TextInput(attrs={
                'class': 'form-control', 'maxlength': 200, 'placeholder': 'Ej: Influenza con otras manifestaciones respiratorias',
                'data-msg-requerido': 'Ingresa el nombre de la enfermedad.',
            }),
        }
        error_messages = {
            'codigo': {'required': 'Ingresa el código CIE-10.'},
            'nombre': {'required': 'Ingresa el nombre de la enfermedad.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['codigo'].required = True
        self.fields['nombre'].required = True
        self.fields['codigo'].help_text = 'Una letra y dos dígitos, con subcódigo opcional. Ej: J11, J11.1'

    def clean_codigo(self):
        codigo = self.cleaned_data.get('codigo', '').strip().upper()
        if not REGEX_CIE10.match(codigo):
            raise ValidationError('El código CIE-10 no es válido. Usa una letra y dos dígitos, por ejemplo J11 o J11.1.')
        if Enfermedad.objects.filter(codigo__iexact=codigo).exists():
            raise ValidationError('Ya existe una enfermedad registrada con este código CIE-10.')
        return codigo

    def clean_nombre(self):
        nombre = _limpiar(self.cleaned_data.get('nombre', ''))
        if len(nombre) < 3:
            raise ValidationError('El nombre debe tener al menos 3 caracteres.')
        if not REGEX_TEXTO.match(nombre):
            raise ValidationError('Solo se permiten letras, números, espacios y los signos + - / . , ( ) %')
        clave = _normalizar(nombre)
        for existente in Enfermedad.objects.values_list('nombre', flat=True):
            if _normalizar(existente) == clave:
                raise ValidationError('Ya existe una enfermedad registrada con este nombre.')
        return nombre
