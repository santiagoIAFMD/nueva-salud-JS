"""Exportación a Excel del resumen financiero y del informe de atenciones EPS."""
from decimal import Decimal
from io import BytesIO

from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from historia.models import ConsultaMedica
from catalogos.models import Enfermedad

from .models import AtencionEPS, Pago
from .tests import BaseFacturacion, crear_usuario
from usuarios.models import Usuario


def abrir(respuesta):
    return load_workbook(BytesIO(respuesta.content))


def valores(ws):
    return [[c.value for c in fila] for fila in ws.iter_rows()]


class ExportarBase(BaseFacturacion):
    def setUp(self):
        super().setUp()
        self.pago_ef = Pago.objects.create(
            consulta=self.consulta_part, valor=80000, metodo_pago='EFECTIVO', valor_recibido=100000,
            valor_devuelto=20000, registrado_por=self.recep, observaciones='=1+1')
        self.pago_tj = Pago.objects.create(
            consulta=self.nueva_consulta(self.particular), valor=80000, metodo_pago='TARJETA',
            tipo_tarjeta='CREDITO', franquicia='VISA', ultimos_digitos='4321', numero_aprobacion='APR998',
            registrado_por=self.recep)
        self.eps_rad = AtencionEPS.objects.create(
            consulta=self.consulta_eps, eps='EPS Sura', numero_autorizacion='AUT1', numero_radicado='RAD-1',
            cuota_moderadora=5000, metodo_pago_cuota='EFECTIVO', valor_recibido=5000, valor_devuelto=0,
            valor_facturable=75000, registrado_por=self.recep)
        self.eps_sin = AtencionEPS.objects.create(
            consulta=self.nueva_consulta(self.eps), eps='Nueva EPS', cuota_moderadora=5000,
            metodo_pago_cuota='TARJETA', tipo_tarjeta='DEBITO', franquicia='MASTERCARD', ultimos_digitos='1111',
            numero_aprobacion='A1', valor_facturable=75000, registrado_por=self.recep)
        hoy = timezone.localdate().isoformat()
        self.q = {'desde': hoy, 'hasta': hoy, 'tipo': 'TODOS'}


class ExportarResumenTests(ExportarBase):
    def setUp(self):
        super().setUp()
        self.entrar(self.admin)
        self.url = reverse('exportar_resumen_excel')

    def test_descarga_un_xlsx_con_nombre_por_periodo(self):
        r = self.client.get(self.url, self.q)
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r['Content-Type'])
        hoy = timezone.localdate().isoformat()
        self.assertIn(f'resumen_financiero_{hoy}_a_{hoy}.xlsx', r['Content-Disposition'])
        self.assertIn('attachment', r['Content-Disposition'])

    def test_hojas_y_totales_coinciden_con_la_pantalla(self):
        wb = abrir(self.client.get(self.url, self.q))
        self.assertEqual(wb.sheetnames, ['Resumen', 'Por método de pago', 'Por EPS', 'Por médico', 'Por día',
                                         'Detalle de cobros'])
        pantalla = self.client.get(reverse('resumen_financiero'), self.q).context
        resumen = {f[0]: f[1] for f in valores(wb['Resumen']) if f[0] and isinstance(f[1], (int, float))}
        self.assertEqual(resumen['Total de ingresos'], int(pantalla['total_ingresos']))
        self.assertEqual(resumen['Facturable a EPS'], int(pantalla['total_eps']))
        self.assertEqual(resumen['Total de ingresos'], 80000 * 2 + 5000 * 2 + 75000 * 2)

    def test_detalle_trae_datos_de_pago_y_totales(self):
        wb = abrir(self.client.get(self.url, self.q))
        filas = valores(wb['Detalle de cobros'])
        enc = next(i for i, f in enumerate(filas) if f[0] == 'Código')
        datos = filas[enc + 1: enc + 5]
        self.assertEqual(len(datos), 4)
        textos = ' | '.join(str(x) for f in datos for x in f)
        for t in ('Crédito Visa ····4321', 'Aprob. APR998', 'Débito Mastercard ····1111', 'RAD-1', 'Sin radicar',
                  'Recibido $100.000 · Devuelto $20.000'):
            self.assertIn(t, textos)
        total = filas[enc + 5]
        self.assertEqual(total[0], 'Totales')
        self.assertEqual(total[9], 170000)
        self.assertEqual(total[10], 150000)

    def test_valores_numericos_son_numeros_y_tienen_formato_de_pesos(self):
        ws = abrir(self.client.get(self.url, self.q))['Detalle de cobros']
        celdas = [c for fila in ws.iter_rows() for c in fila if c.value == 80000]
        self.assertTrue(celdas)
        self.assertTrue(all(isinstance(c.value, int) and c.number_format == '"$"#,##0' for c in celdas))

    def test_un_texto_que_empieza_por_igual_no_se_vuelve_formula(self):
        ws = abrir(self.client.get(self.url, self.q))['Detalle de cobros']
        celdas = [c for fila in ws.iter_rows() for c in fila if c.value == '=1+1']
        self.assertEqual(len(celdas), 1)
        self.assertEqual(celdas[0].data_type, 's')

    def test_respeta_los_filtros(self):
        wb = abrir(self.client.get(self.url, {**self.q, 'tipo': 'EPS'}))
        filas = valores(wb['Detalle de cobros'])
        enc = next(i for i, f in enumerate(filas) if f[0] == 'Código')
        self.assertEqual(len([f for f in filas[enc + 1:] if f[0] and str(f[0]).startswith('ATN-')]), 2)
        self.assertFalse(any(str(f[0]).startswith('PAG-') for f in filas[enc + 1:] if f[0]))
        wb = abrir(self.client.get(self.url, {**self.q, 'metodo': 'TARJETA'}))
        filas = valores(wb['Detalle de cobros'])
        self.assertEqual(len([f for f in filas if f[0] and str(f[0])[:4] in ('PAG-', 'ATN-')]), 2)

    def test_sin_movimientos_igual_descarga_un_libro_valido(self):
        r = self.client.get(self.url, {'desde': '2020-01-01', 'hasta': '2020-01-31'})
        self.assertEqual(r.status_code, 200)
        wb = abrir(r)
        self.assertEqual(wb['Resumen']['A1'].value, 'Nueva Salud JS — Resumen financiero')

    def test_fechas_invalidas_vuelven_al_resumen_con_aviso(self):
        r = self.client.get(self.url, {'desde': '2026-05-10', 'hasta': '2026-05-01'}, follow=True)
        self.assertRedirects(r, reverse('resumen_financiero'))
        self.assertContains(r, 'Corrige los filtros')

    def test_el_boton_aparece_con_los_filtros(self):
        r = self.client.get(reverse('resumen_financiero'), {**self.q, 'metodo': 'TARJETA'})
        self.assertContains(r, 'Exportar a Excel')
        self.assertIn('metodo=TARJETA', r.context['qs'])

    def test_solo_el_administrador_exporta(self):
        for usuario in (self.recep, self.medico):
            self.entrar(usuario)
            self.assertEqual(self.client.get(self.url, self.q).status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.get(self.url, self.q).status_code, 302)


class ExportarInformeEPSTests(ExportarBase):
    def setUp(self):
        super().setUp()
        e = Enfermedad.objects.get(codigo='J02.9')
        self.consulta_eps.enfermedades.add(e)
        self.entrar(self.medico)
        self.url = reverse('exportar_informe_eps_excel')

    def test_descarga_con_las_columnas_del_informe(self):
        r = self.client.get(self.url, {'desde': self.q['desde'], 'hasta': self.q['hasta']})
        self.assertEqual(r.status_code, 200)
        self.assertIn('informe_atenciones_eps_', r['Content-Disposition'])
        filas = valores(abrir(r)['Atenciones EPS'])
        enc = next(i for i, f in enumerate(filas) if f[0] == 'Fecha de atención')
        self.assertEqual(filas[enc], ['Fecha de atención', 'Paciente', 'Documento', 'EPS', 'Diagnóstico',
                                      'Código de atención'])
        datos = filas[enc + 1:]
        datos = [f for f in datos if f[0]]
        self.assertEqual(len(datos), 2)
        primera = datos[0]
        self.assertEqual((primera[1], primera[3], primera[5]), ('Carlos Ruiz Díaz', 'EPS Sura', self.eps_rad.codigo))
        self.assertIn('Faringitis aguda', primera[4])
        self.assertIn('Sin diagnóstico registrado', datos[1][4])
        self.assertIn('9988776', primera[2])

    def test_respeta_el_rango_y_la_pantalla_trae_el_boton(self):
        r = self.client.get(self.url, {'desde': '2020-01-01', 'hasta': '2020-01-31'})
        filas = [f for f in valores(abrir(r)['Atenciones EPS']) if f[0] and str(f[5]).startswith('ATN-')]
        self.assertEqual(filas, [])
        pantalla = self.client.get(reverse('informe_atenciones_eps'), {'desde': self.q['desde'], 'hasta': self.q['hasta']})
        self.assertContains(pantalla, 'Exportar a Excel')

    def test_rango_invalido_vuelve_al_informe(self):
        r = self.client.get(self.url, {'desde': '2026-05-10', 'hasta': '2026-05-01'}, follow=True)
        self.assertRedirects(r, reverse('informe_atenciones_eps'))
        self.assertContains(r, 'Corrige las fechas')

    def test_solo_el_medico_exporta(self):
        for usuario in (self.recep, self.admin):
            self.entrar(usuario)
            self.assertEqual(self.client.get(self.url, self.q).status_code, 302)
