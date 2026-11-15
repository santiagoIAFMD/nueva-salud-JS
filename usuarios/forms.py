import re

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from pacientes.forms import REGEX_NOMBRE, REGEX_TELEFONO, ResaltarErroresMixin

from .models import Usuario

REGEX_REGISTRO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9./-]*$')
REGEX_USUARIO = re.compile(r'^[A-Za-z0-9_.@+-]+$')


def dividir_nombre(nombre_completo):
    """'Ana María Gómez Ruiz' -> ('Ana María', 'Gómez Ruiz'): mitad para nombres y mitad para apellidos."""
    palabras = nombre_completo.split()
    corte = (len(palabras) + 1) // 2
    return ' '.join(palabras[:corte]), ' '.join(palabras[corte:])


class DatosMedicoForm(ResaltarErroresMixin, forms.Form):
    """Campos comunes del médico (RF-21 y RF-23)."""

    nombre_completo = forms.CharField(
        label='Nombre completo', max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'maxlength': 150, 'placeholder': 'Ej: María José Pérez Gómez',
            'data-msg-requerido': 'Ingresa el nombre completo del médico.',
        }),
        error_messages={'required': 'Ingresa el nombre completo del médico.'},
    )
    especialidad = forms.CharField(
        label='Especialidad', max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'maxlength': 100, 'placeholder': 'Ej: Medicina General',
            'data-msg-requerido': 'Ingresa la especialidad del médico.',
        }),
        error_messages={'required': 'Ingresa la especialidad del médico.'},
    )
    telefono = forms.CharField(
        label='Teléfono', max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'maxlength': 20, 'inputmode': 'tel', 'placeholder': 'Ej: 3001234567',
            'data-msg-requerido': 'Ingresa el teléfono del médico.',
        }),
        error_messages={'required': 'Ingresa el teléfono del médico.'},
    )
    email = forms.EmailField(
        label='Correo electrónico',
        widget=forms.EmailInput(attrs={
            'class': 'form-control', 'placeholder': 'Ej: medico@correo.com',
            'data-msg-requerido': 'Ingresa el correo electrónico del médico.',
            'data-msg-invalido': 'El correo no es válido. Debe tener el formato nombre@dominio.com.',
        }),
        error_messages={
            'required': 'Ingresa el correo electrónico del médico.',
            'invalid': 'El correo no es válido. Debe tener el formato nombre@dominio.com.',
        },
    )

    def __init__(self, *args, medico=None, **kwargs):
        self.medico = medico  # médico que se está editando (None al registrar)
        super().__init__(*args, **kwargs)

    def clean_nombre_completo(self):
        nombre = ' '.join(self.cleaned_data['nombre_completo'].split())
        if len(nombre.split()) < 2:
            raise ValidationError('Ingresa el nombre y el apellido del médico.')
        if not REGEX_NOMBRE.match(nombre):
            raise ValidationError('El nombre solo puede tener letras, espacios, apóstrofes y guiones.')
        return nombre

    def clean_especialidad(self):
        especialidad = ' '.join(self.cleaned_data['especialidad'].split())
        if not REGEX_NOMBRE.match(especialidad):
            raise ValidationError('La especialidad solo puede tener letras y espacios.')
        return especialidad

    def clean_telefono(self):
        telefono = re.sub(r'[\s-]', '', self.cleaned_data['telefono'])
        if not REGEX_TELEFONO.match(telefono):
            raise ValidationError('El teléfono debe tener entre 7 y 15 dígitos (puede iniciar con +).')
        return telefono

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        otros = Usuario.objects.filter(email__iexact=email)
        if self.medico:
            otros = otros.exclude(pk=self.medico.pk)
        if otros.exists():
            raise ValidationError('Ya existe un usuario registrado con este correo electrónico.')
        return email


class RegistrarMedicoForm(DatosMedicoForm):
    """RF-21: Registrar Usuario Nuevo (médico)."""

    registro_medico = forms.CharField(
        label='Número de registro médico', max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'maxlength': 50, 'placeholder': 'Ej: RM-12345',
            'data-msg-requerido': 'Ingresa el número de registro médico.',
        }),
        error_messages={'required': 'Ingresa el número de registro médico.'},
    )
    username = forms.CharField(
        label='Nombre de usuario', max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'maxlength': 150, 'autocomplete': 'off', 'placeholder': 'Ej: mperez',
            'data-msg-requerido': 'Ingresa el nombre de usuario con el que ingresará el médico.',
        }),
        error_messages={'required': 'Ingresa el nombre de usuario con el que ingresará el médico.'},
    )
    password1 = forms.CharField(
        label='Contraseña', strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control', 'autocomplete': 'new-password',
            'data-msg-requerido': 'Ingresa una contraseña para el médico.',
        }),
        error_messages={'required': 'Ingresa una contraseña para el médico.'},
        help_text='Mínimo 8 caracteres, que no sea solo numérica ni demasiado común.',
    )
    password2 = forms.CharField(
        label='Confirmar contraseña', strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control', 'autocomplete': 'new-password',
            'data-msg-requerido': 'Repite la contraseña para confirmarla.',
        }),
        error_messages={'required': 'Repite la contraseña para confirmarla.'},
    )

    field_order = [
        'nombre_completo', 'registro_medico', 'especialidad', 'telefono', 'email',
        'username', 'password1', 'password2',
    ]

    def clean_registro_medico(self):
        registro = self.cleaned_data['registro_medico'].strip().upper()
        if not REGEX_REGISTRO.match(registro):
            raise ValidationError('El registro médico solo puede tener letras, números, punto, guion y diagonal.')
        if Usuario.objects.filter(registro_medico__iexact=registro).exists():
            raise ValidationError('Ya existe un médico registrado con este número de registro médico.')
        return registro

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if not REGEX_USUARIO.match(username):
            raise ValidationError('El usuario solo puede tener letras, números y los símbolos . _ - @ +')
        if Usuario.objects.filter(username__iexact=username).exists():
            raise ValidationError('Este nombre de usuario ya está en uso. Elige otro.')
        return username

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get('password1'), datos.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'Las contraseñas no coinciden.')
        elif p1:
            candidato = Usuario(
                username=datos.get('username', ''), email=datos.get('email', ''),
                first_name=dividir_nombre(datos.get('nombre_completo', ''))[0],
            )
            try:
                validate_password(p1, candidato)
            except ValidationError as e:
                self.add_error('password1', e)
        return datos

    def guardar(self):
        d = self.cleaned_data
        nombres, apellidos = dividir_nombre(d['nombre_completo'])
        return Usuario.objects.create_user(
            username=d['username'], email=d['email'], password=d['password1'],
            first_name=nombres, last_name=apellidos, rol=Usuario.Rol.MEDICO,
            registro_medico=d['registro_medico'], especialidad=d['especialidad'],
            telefono=d['telefono'],
        )


class ActualizarMedicoForm(DatosMedicoForm):
    """RF-23: nombre, especialidad, teléfono, correo y contraseña (opcional)."""

    password1 = forms.CharField(
        label='Nueva contraseña', strip=False, required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
        help_text='Déjala en blanco para conservar la contraseña actual.',
    )
    password2 = forms.CharField(
        label='Confirmar nueva contraseña', strip=False, required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
    )

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get('password1'), datos.get('password2')
        if p1 or p2:
            if p1 != p2:
                self.add_error('password2', 'Las contraseñas no coinciden.')
            else:
                try:
                    validate_password(p1, self.medico)
                except ValidationError as e:
                    self.add_error('password1', e)
        return datos

    def guardar(self):
        d = self.cleaned_data
        m = self.medico
        m.first_name, m.last_name = dividir_nombre(d['nombre_completo'])
        m.especialidad = d['especialidad']
        m.telefono = d['telefono']
        m.email = d['email']
        if d.get('password1'):
            m.set_password(d['password1'])
        m.save()
        return m
