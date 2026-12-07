import importlib

from django.test import TestCase
from django.urls import reverse

from usuarios.models import Usuario

from .models import Enfermedad, Medicamento

DATOS_MED = {
    'nombre': 'Naproxeno', 'principio_activo': 'Naproxeno sódico', 'presentacion': 'Tableta 500 mg',
    'unidad_medida': 'mg', 'codigo': 'm01ae02',
}


class BaseCatalogos(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user('admin1', password='x12345678', rol=Usuario.Rol.ADMINISTRADOR)
        self.medico = Usuario.objects.create_user('medico1', password='x12345678', rol=Usuario.Rol.MEDICO)
        self.recep = Usuario.objects.create_user('recep1', password='x12345678', rol=Usuario.Rol.RECEPCIONISTA)


class DatosInicialesTests(TestCase):
    def test_catalogos_cargados_por_las_migraciones(self):
        self.assertGreater(Medicamento.objects.count(), 50)
        self.assertGreater(Enfermedad.objects.count(), 50)

    def test_medicamentos_iniciales_tienen_principio_activo_y_codigo(self):
        m = Medicamento.objects.get(nombre='Acetaminofén jarabe')
        self.assertEqual((m.principio_activo, m.unidad_medida, m.codigo), ('Acetaminofén', 'mg/5 mL', 'N02BE01'))
        self.assertEqual(Medicamento.objects.get(nombre='Ibuprofeno suspensión').principio_activo, 'Ibuprofeno')
        self.assertFalse(Medicamento.objects.filter(principio_activo='').exists())

    def test_funciones_de_relleno_de_la_migracion(self):
        mod = importlib.import_module('catalogos.migrations.0005_completar_datos_medicamentos')
        casos = {'Tableta 500 mg': 'mg', 'Jarabe 150 mg/5 mL': 'mg/5 mL', 'Tableta 50 mcg': 'mcg',
                 'Cápsula 1000 UI': 'UI', 'Crema 1%': '%', 'Inhalador': '', 'Tableta': '', 'Jarabe': ''}
        for presentacion, esperado in casos.items():
            self.assertEqual(mod.unidad_desde_presentacion(presentacion), esperado, presentacion)
        self.assertEqual(mod.principio_desde_nombre('Fluticasona nasal'), 'Fluticasona')
        self.assertEqual(mod.principio_desde_nombre('Amoxicilina + ácido clavulánico'), 'Amoxicilina + ácido clavulánico')


class PermisosCatalogosTests(BaseCatalogos):
    def test_listados_para_medico_y_administrador(self):
        urls = [reverse('listado_medicamentos'), reverse('listado_enfermedades')]
        for usuario in (self.admin, self.medico):
            self.client.force_login(usuario)
            for u in urls:
                self.assertEqual(self.client.get(u).status_code, 200, u)
        self.client.force_login(self.recep)
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302, u)
        self.client.logout()
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302, u)

    def test_solo_el_administrador_registra(self):
        urls = [reverse('registrar_medicamento'), reverse('registrar_enfermedad')]
        self.client.force_login(self.admin)
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        for usuario in (self.medico, self.recep):
            self.client.force_login(usuario)
            for u in urls:
                self.assertEqual(self.client.get(u).status_code, 302, u)
                self.assertEqual(self.client.post(u, DATOS_MED).status_code, 302, u)
        self.assertFalse(Medicamento.objects.filter(nombre='Naproxeno').exists())


class RegistrarMedicamentoTests(BaseCatalogos):
    """RF-29: nombre, principio activo, presentación y unidad de medida; sin nombres repetidos."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = reverse('registrar_medicamento')

    def test_registro_valido_y_se_ofrece_al_medico(self):
        r = self.client.post(self.url, DATOS_MED, follow=True)
        self.assertRedirects(r, reverse('listado_medicamentos'))
        self.assertContains(r, 'se registró correctamente')
        m = Medicamento.objects.get(nombre='Naproxeno')
        self.assertEqual((m.principio_activo, m.presentacion, m.unidad_medida, m.codigo, m.activo),
                         ('Naproxeno sódico', 'Tableta 500 mg', 'mg', 'M01AE02', True))
        from historia.forms import ConsultaMedicaForm
        self.assertIn(m, ConsultaMedicaForm().fields['medicamentos'].queryset)

    def test_codigo_atc_es_opcional(self):
        self.client.post(self.url, {**DATOS_MED, 'codigo': ''})
        self.assertEqual(Medicamento.objects.get(nombre='Naproxeno').codigo, '')

    def test_campos_obligatorios(self):
        r = self.client.post(self.url, {})
        for texto in ('Ingresa el nombre del medicamento', 'Ingresa el principio activo',
                      'Ingresa la presentación', 'Selecciona la unidad de medida'):
            self.assertContains(r, texto)
        self.assertFalse(Medicamento.objects.filter(nombre='').exists())

    def test_no_permite_dos_medicamentos_con_el_mismo_nombre(self):
        for nombre in ('Acetaminofén', 'acetaminofen', '  ACETAMINOFÉN  ', 'Acetaminofén'):
            r = self.client.post(self.url, {**DATOS_MED, 'nombre': nombre})
            self.assertContains(r, 'Ya existe un medicamento registrado con este nombre', msg_prefix=nombre)
        self.assertEqual(Medicamento.objects.filter(nombre__icontains='acetaminof').count(), 2)
        self.client.post(self.url, DATOS_MED)
        r = self.client.post(self.url, {**DATOS_MED, 'principio_activo': 'Otro'})
        self.assertContains(r, 'Ya existe un medicamento registrado con este nombre')
        self.assertEqual(Medicamento.objects.filter(nombre='Naproxeno').count(), 1)

    def test_formatos_invalidos(self):
        r = self.client.post(self.url, {**DATOS_MED, 'unidad_medida': 'kilos'})
        self.assertContains(r, 'Elige una unidad de medida de la lista')
        r = self.client.post(self.url, {**DATOS_MED, 'codigo': '123'})
        self.assertContains(r, 'código ATC debe tener 7 caracteres')
        r = self.client.post(self.url, {**DATOS_MED, 'nombre': '<script>alert(1)</script>'})
        self.assertContains(r, 'Solo se permiten letras')
        r = self.client.post(self.url, {**DATOS_MED, 'nombre': '   '})
        self.assertContains(r, 'Ingresa el nombre del medicamento')
        r = self.client.post(self.url, {**DATOS_MED, 'nombre': 'A' * 201})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Medicamento.objects.filter(nombre__startswith='AAAA').exists())

    def test_espacios_repetidos_se_normalizan(self):
        self.client.post(self.url, {**DATOS_MED, 'nombre': '  Naproxeno   sódico  '})
        self.assertTrue(Medicamento.objects.filter(nombre='Naproxeno sódico').exists())


class ListadoMedicamentosTests(BaseCatalogos):
    """RF-30: búsqueda por nombre o principio activo."""

    def setUp(self):
        super().setUp()
        Medicamento.objects.create(nombre='Brufen', principio_activo='Ibuprofeno', presentacion='Tableta 400 mg',
                                   unidad_medida='mg')
        Medicamento.objects.create(nombre='Medicamento retirado', principio_activo='Nada', activo=False)
        self.url = reverse('listado_medicamentos')
        self.client.force_login(self.medico)

    def nombres(self, **q):
        return [m.nombre for m in self.client.get(self.url, q).context['pagina']]

    def test_busca_por_nombre(self):
        self.assertEqual(self.nombres(q='brufen'), ['Brufen'])
        self.assertIn('Acetaminofén', self.nombres(q='acetaminofen'))

    def test_busca_por_principio_activo(self):
        r = self.nombres(q='ibuprofeno')
        self.assertIn('Brufen', r)
        self.assertIn('Ibuprofeno', r)

    def test_varias_palabras_y_sin_tildes(self):
        self.assertEqual(self.nombres(q='ibuprofeno brufen'), ['Brufen'])
        self.assertEqual(self.nombres(q='ACETAMINOFEN jarabe'), ['Acetaminofén jarabe'])

    def test_sin_resultados(self):
        r = self.client.get(self.url, {'q': 'zzzz'})
        self.assertContains(r, 'No se encontró ningún medicamento')
        self.assertEqual(r.context['total'], 0)

    def test_el_medico_no_ve_inactivos_pero_el_administrador_si(self):
        self.assertNotIn('Medicamento retirado', self.nombres())
        self.assertNotIn('Medicamento retirado', self.nombres(q='retirado'))
        self.client.force_login(self.admin)
        self.assertEqual(self.nombres(q='retirado'), ['Medicamento retirado'])
        self.assertContains(self.client.get(self.url, {'q': 'retirado'}), 'Inactivo')

    def test_paginacion_conserva_la_busqueda(self):
        r = self.client.get(self.url)
        self.assertEqual(len(r.context['pagina']), 20)
        self.assertContains(r, 'Siguiente')
        r = self.client.get(self.url, {'q': 'a', 'pagina': 2})
        self.assertContains(r, 'q=a&pagina=1')
        self.assertEqual(self.client.get(self.url, {'pagina': 'abc'}).status_code, 200)
        self.assertEqual(self.client.get(self.url, {'pagina': 999}).status_code, 200)

    def test_muestra_las_columnas_del_requisito(self):
        r = self.client.get(self.url, {'q': 'brufen'})
        for t in ('Principio activo', 'Presentación', 'Unidad', 'Tableta 400 mg'):
            self.assertContains(r, t)
        self.assertNotContains(r, 'Nuevo medicamento')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), 'Nuevo medicamento')


class EnfermedadesTests(BaseCatalogos):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = reverse('registrar_enfermedad')

    def test_registro_valido_y_disponible_en_la_consulta(self):
        r = self.client.post(self.url, {'codigo': 'j10.1', 'nombre': 'Influenza por virus identificado con manifestaciones respiratorias'},
                             follow=True)
        self.assertRedirects(r, reverse('listado_enfermedades'))
        e = Enfermedad.objects.get(codigo='J10.1')
        self.assertTrue(e.activo)
        from historia.forms import ConsultaMedicaForm
        self.assertIn(e, ConsultaMedicaForm().fields['enfermedades'].queryset)

    def test_obligatorios_y_formato_cie10(self):
        r = self.client.post(self.url, {})
        self.assertContains(r, 'Ingresa el código CIE-10')
        self.assertContains(r, 'Ingresa el nombre de la enfermedad')
        for malo in ('11', 'JJ1', 'J111', 'J11.123', 'J 11', '<b>'):
            r = self.client.post(self.url, {'codigo': malo, 'nombre': 'Algo válido'})
            self.assertContains(r, 'código CIE-10 no es válido', msg_prefix=malo)

    def test_no_repite_codigo_ni_nombre(self):
        r = self.client.post(self.url, {'codigo': 'J02.9', 'nombre': 'Otra faringitis'})
        self.assertContains(r, 'Ya existe una enfermedad registrada con este código')
        r = self.client.post(self.url, {'codigo': 'Z99', 'nombre': 'faringitis aguda, no especificada'})
        self.assertContains(r, 'Ya existe una enfermedad registrada con este nombre')
        self.assertFalse(Enfermedad.objects.filter(codigo='Z99').exists())

    def test_listado_busca_por_codigo_y_nombre(self):
        url = reverse('listado_enfermedades')
        nombres = lambda q: [e.codigo for e in self.client.get(url, {'q': q}).context['pagina']]
        self.assertEqual(nombres('J02.9'), ['J02.9'])
        self.assertIn('K29.7', nombres('gastritis'))
        self.assertEqual(nombres('zzzz'), [])
