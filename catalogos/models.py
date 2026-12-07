from django.db import models


class Enfermedad(models.Model):
    """Catálogo de enfermedades / diagnósticos (selección, no texto libre)."""
    codigo = models.CharField(max_length=20, blank=True, verbose_name='Código')
    nombre = models.CharField(max_length=200, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Enfermedad'
        verbose_name_plural = 'Enfermedades'
        ordering = ['nombre']

    def __str__(self):
        if self.codigo:
            return f'{self.codigo} - {self.nombre}'
        return self.nombre


class Medicamento(models.Model):
    """Catálogo de medicamentos (selección, no texto libre). Código ATC de la OMS."""
    codigo = models.CharField(max_length=20, blank=True, verbose_name='Código ATC')
    nombre = models.CharField(max_length=200, unique=True)
    principio_activo = models.CharField(max_length=200, blank=True, verbose_name='Principio activo')
    presentacion = models.CharField(max_length=100, blank=True, verbose_name='Presentación')
    unidad_medida = models.CharField(max_length=50, blank=True, verbose_name='Unidad de medida')
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Medicamento'
        verbose_name_plural = 'Medicamentos'
        ordering = ['nombre']

    def __str__(self):
        base = f'{self.nombre} ({self.presentacion})' if self.presentacion else self.nombre
        if self.codigo:
            return f'{self.codigo} - {base}'
        return base

