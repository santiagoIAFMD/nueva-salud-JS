from django.test import TestCase
from django.urls import reverse

from .models import Usuario

DATOS = {
    'nombre_completo': 'Ana María Gómez Ruiz', 'registro_medico': 'rm-777', 'especialidad': 'Pediatría',
    'telefono': '300 123 4567', 'email': 'ana@correo.com', 'username': 'agomez',
    'password1': 'ClaveSegura#2026', 'password2': 'ClaveSegura#2026',
}


class BaseUsuarios(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user('admin1', password='x12345678', rol=Usuario.Rol.ADMINISTRADOR)
        self.recep = Usuario.objects.create_user('recep', password='x12345678', rol=Usuario.Rol.RECEPCIONISTA)
        self.medico = Usuario.objects.create_user(
            'carlos', password='x12345678', rol=Usuario.Rol.MEDICO, first_name='Carlos', last_name='Ramírez',
            registro_medico='RM-12345', especialidad='Medicina General', email='carlos@correo.com')


class PermisosMedicosTests(BaseUsuarios):
    def test_solo_el_administrador_accede(self):
        urls = [reverse('consultar_medicos'), reverse('registrar_medico'),
                reverse('detalle_medico', args=[self.medico.pk]),
                reverse('actualizar_medico', args=[self.medico.pk]),
                reverse('inactivar_medico', args=[self.medico.pk])]
        self.client.force_login(self.admin)
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        for usuario in (self.recep, self.medico):
            self.client.force_login(usuario)
            for u in urls:
                self.assertEqual(self.client.get(u).status_code, 302, u)
        self.client.logout()
        self.assertEqual(self.client.get(urls[0]).status_code, 302)

    def test_no_se_puede_inactivar_con_get_ni_siendo_recepcionista(self):
        self.client.force_login(self.recep)
        self.client.post(reverse('inactivar_medico', args=[self.medico.pk]))
        self.medico.refresh_from_db()
        self.assertTrue(self.medico.is_active)

    def test_el_crud_no_toca_a_usuarios_que_no_son_medicos(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('detalle_medico', args=[self.recep.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('inactivar_medico', args=[self.admin.pk])).status_code, 404)


class RegistrarMedicoTests(BaseUsuarios):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = reverse('registrar_medico')

    def test_registro_valido(self):
        r = self.client.post(self.url, DATOS)
        m = Usuario.objects.get(username='agomez')
        self.assertRedirects(r, reverse('detalle_medico', args=[m.pk]))
        self.assertEqual(m.rol, Usuario.Rol.MEDICO)
        self.assertEqual(m.get_full_name(), 'Ana María Gómez Ruiz')
        self.assertEqual(m.registro_medico, 'RM-777')
        self.assertEqual(m.telefono, '3001234567')
        self.assertTrue(m.is_active)
        self.assertTrue(m.check_password('ClaveSegura#2026'))

    def test_el_medico_nuevo_puede_iniciar_sesion_y_va_a_su_panel(self):
        self.client.post(self.url, DATOS)
        self.client.logout()
        r = self.client.post(reverse('login'), {'username': 'agomez', 'password': 'ClaveSegura#2026'})
        self.assertRedirects(r, reverse('dashboard_medico'))

    def test_campos_obligatorios(self):
        r = self.client.post(self.url, {})
        for texto in ('Ingresa el nombre completo', 'Ingresa el número de registro médico', 'Ingresa la especialidad',
                      'Ingresa el teléfono', 'Ingresa el correo', 'Ingresa el nombre de usuario', 'Ingresa una contraseña'):
            self.assertContains(r, texto)
        self.assertEqual(Usuario.objects.filter(rol=Usuario.Rol.MEDICO).count(), 1)

    def test_duplicados(self):
        r = self.client.post(self.url, {**DATOS, 'registro_medico': 'rm-12345'})
        self.assertContains(r, 'Ya existe un médico registrado con este número de registro médico')
        r = self.client.post(self.url, {**DATOS, 'username': 'CARLOS'})
        self.assertContains(r, 'ya está en uso')
        r = self.client.post(self.url, {**DATOS, 'email': 'Carlos@Correo.com'})
        self.assertContains(r, 'Ya existe un usuario registrado con este correo')

    def test_formatos_invalidos(self):
        r = self.client.post(self.url, {**DATOS, 'nombre_completo': 'Ana'})
        self.assertContains(r, 'nombre y el apellido')
        r = self.client.post(self.url, {**DATOS, 'nombre_completo': 'Ana 123'})
        self.assertContains(r, 'solo puede tener letras')
        r = self.client.post(self.url, {**DATOS, 'telefono': '12ab'})
        self.assertContains(r, 'entre 7 y 15 dígitos')
        r = self.client.post(self.url, {**DATOS, 'email': 'no-es-correo'})
        self.assertContains(r, 'El correo no es válido')
        r = self.client.post(self.url, {**DATOS, 'username': 'con espacio'})
        self.assertContains(r, 'letras, números')
        self.assertFalse(Usuario.objects.filter(registro_medico='RM-777').exists())

    def test_contrasenas(self):
        r = self.client.post(self.url, {**DATOS, 'password2': 'otra'})
        self.assertContains(r, 'Las contraseñas no coinciden')
        r = self.client.post(self.url, {**DATOS, 'password1': '12345678', 'password2': '12345678'})
        self.assertContains(r, 'is-invalid')
        self.assertFalse(Usuario.objects.filter(username='agomez').exists())

    def test_xss_en_el_nombre_no_se_ejecuta(self):
        self.client.post(self.url, {**DATOS, 'nombre_completo': '<b>Ana</b> Gómez'})
        self.assertFalse(Usuario.objects.filter(username='agomez').exists())


class ConsultarMedicosTests(BaseUsuarios):
    def setUp(self):
        super().setUp()
        Usuario.objects.create_user('maria', password='x12345678', rol=Usuario.Rol.MEDICO, first_name='María José',
                                    last_name='Pérez Gómez', registro_medico='RM-999', especialidad='Cardiología',
                                    is_active=False)
        self.client.force_login(self.admin)
        self.url = reverse('consultar_medicos')

    def test_lista_solo_medicos(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Carlos Ramírez')
        self.assertContains(r, 'María José Pérez Gómez')
        self.assertNotContains(r, 'recep')
        self.assertEqual(r.context['total'], 2)

    def test_busca_por_registro_medico(self):
        r = self.client.get(self.url, {'q': 'rm-999'})
        self.assertEqual([m.username for m in r.context['medicos']], ['maria'])

    def test_busca_por_nombre_sin_importar_tildes_ni_mayusculas(self):
        for q in ('maria jose', 'MARÍA PÉREZ', 'perez gomez'):
            r = self.client.get(self.url, {'q': q})
            self.assertEqual([m.username for m in r.context['medicos']], ['maria'], q)

    def test_sin_resultados(self):
        r = self.client.get(self.url, {'q': 'zzz'})
        self.assertContains(r, 'No se encontró ningún médico')

    def test_filtro_por_estado(self):
        self.assertEqual(self.client.get(self.url, {'estado': 'ACTIVOS'}).context['total'], 1)
        self.assertEqual(self.client.get(self.url, {'estado': 'INACTIVOS'}).context['total'], 1)
        self.assertEqual(self.client.get(self.url, {'estado': 'raro'}).context['total'], 2)

    def test_el_detalle_muestra_los_datos(self):
        r = self.client.get(reverse('detalle_medico', args=[self.medico.pk]))
        for t in ('RM-12345', 'Medicina General', 'carlos@correo.com', 'Activo'):
            self.assertContains(r, t)


class ActualizarMedicoTests(BaseUsuarios):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = reverse('actualizar_medico', args=[self.medico.pk])
        self.datos = {'nombre_completo': 'Carlos Andrés Ramírez', 'especialidad': 'Cardiología',
                      'telefono': '3109998888', 'email': 'nuevo@correo.com', 'password1': '', 'password2': ''}

    def test_el_formulario_viene_con_los_datos_actuales(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'value="Carlos Ramírez"')
        self.assertContains(r, 'Medicina General')

    def test_actualiza_sin_cambiar_la_contrasena(self):
        r = self.client.post(self.url, self.datos)
        self.assertRedirects(r, reverse('detalle_medico', args=[self.medico.pk]))
        self.medico.refresh_from_db()
        self.assertEqual(self.medico.get_full_name(), 'Carlos Andrés Ramírez')
        self.assertEqual((self.medico.especialidad, self.medico.telefono, self.medico.email),
                         ('Cardiología', '3109998888', 'nuevo@correo.com'))
        self.assertTrue(self.medico.check_password('x12345678'))
        self.assertEqual((self.medico.registro_medico, self.medico.username), ('RM-12345', 'carlos'))

    def test_cambia_la_contrasena(self):
        self.client.post(self.url, {**self.datos, 'password1': 'Nueva#Clave2026', 'password2': 'Nueva#Clave2026'})
        self.medico.refresh_from_db()
        self.assertTrue(self.medico.check_password('Nueva#Clave2026'))

    def test_contrasena_distinta_o_debil_se_rechaza(self):
        r = self.client.post(self.url, {**self.datos, 'password1': 'Nueva#Clave2026', 'password2': 'x'})
        self.assertContains(r, 'Las contraseñas no coinciden')
        r = self.client.post(self.url, {**self.datos, 'password1': '1234', 'password2': '1234'})
        self.assertContains(r, 'is-invalid')
        self.medico.refresh_from_db()
        self.assertTrue(self.medico.check_password('x12345678'))

    def test_no_permite_el_correo_de_otro_pero_si_el_propio(self):
        r = self.client.post(self.url, {**self.datos, 'email': self.admin.email or 'carlos@correo.com'})
        self.assertEqual(r.status_code, 302)
        Usuario.objects.filter(pk=self.admin.pk).update(email='admin@correo.com')
        r = self.client.post(self.url, {**self.datos, 'email': 'admin@correo.com'})
        self.assertContains(r, 'Ya existe un usuario registrado con este correo')

    def test_campos_vacios(self):
        r = self.client.post(self.url, {})
        self.assertContains(r, 'Ingresa el nombre completo')
        self.assertContains(r, 'Ingresa la especialidad')

    def test_no_se_pueden_modificar_registro_ni_usuario_ni_rol(self):
        self.client.post(self.url, {**self.datos, 'registro_medico': 'X', 'username': 'hack', 'rol': 'ADMIN'})
        self.medico.refresh_from_db()
        self.assertEqual((self.medico.registro_medico, self.medico.username, self.medico.rol),
                         ('RM-12345', 'carlos', Usuario.Rol.MEDICO))


class InactivarMedicoTests(BaseUsuarios):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = reverse('inactivar_medico', args=[self.medico.pk])

    def test_pide_confirmacion_y_no_inactiva_con_get(self):
        r = self.client.get(self.url)
        self.assertContains(r, '¿Inactivar al médico Carlos Ramírez?')
        self.medico.refresh_from_db()
        self.assertTrue(self.medico.is_active)

    def test_al_confirmar_queda_inactivo(self):
        r = self.client.post(self.url, follow=True)
        self.assertRedirects(r, reverse('consultar_medicos'))
        self.assertContains(r, 'fue inactivado')
        self.medico.refresh_from_db()
        self.assertFalse(self.medico.is_active)

    def test_el_inactivo_no_puede_ingresar_y_se_le_explica(self):
        self.client.post(self.url)
        self.client.logout()
        r = self.client.post(reverse('login'), {'username': 'carlos', 'password': 'x12345678'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Esta cuenta está inactiva')
        self.assertNotIn('_auth_user_id', self.client.session)
        r = self.client.post(reverse('login'), {'username': 'carlos', 'password': 'incorrecta'})
        self.assertContains(r, 'La contraseña es incorrecta.')

    def test_sesion_abierta_se_cierra_al_inactivar(self):
        medico = self.client.__class__()
        medico.force_login(self.medico)
        self.assertEqual(medico.get(reverse('dashboard_medico')).status_code, 200)
        self.client.post(self.url)
        self.assertEqual(medico.get(reverse('dashboard_medico')).status_code, 302)

    def test_inactivar_dos_veces_y_reactivar(self):
        self.client.post(self.url)
        r = self.client.get(self.url, follow=True)
        self.assertContains(r, 'ya está inactivo')
        self.client.post(reverse('reactivar_medico', args=[self.medico.pk]))
        self.medico.refresh_from_db()
        self.assertTrue(self.medico.is_active)
        self.client.logout()
        r = self.client.post(reverse('login'), {'username': 'carlos', 'password': 'x12345678'})
        self.assertRedirects(r, reverse('dashboard_medico'))
