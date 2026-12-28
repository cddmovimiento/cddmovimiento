from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from ..hooks import post_init_hook, pre_init_hook
from .common import DatosMultiempresa

REGISTRO = "odoo.addons.gruascdd_multiempresa.models.registros_empresa"


@tagged("post_install", "-at_install")
class TestRegistrosEmpresa(TransactionCase, DatosMultiempresa):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()
        cls.dos = cls._usuario("ambas_ficticio", (cls.env.ref("base.group_user") + cls.env.ref(
            "project.group_project_user") + cls.env.ref("fleet.fleet_group_manager")).ids)
        cls._dar_empresas(cls.dos, cls.empresas)
        proyecto = cls.env["project.project"].create({"name": "Sin empresa", "company_id": False})
        cls.tarea_sin = cls.env["project.task"].create({"name": "Sin empresa", "project_id": proyecto.id})

    def _diesel(self, linea):
        return self.env["fleet.vehicle.gas"].with_context(active_test=False).browse(linea.gas_id)

    def _horometro(self, linea):
        return self.env["fleet.vehicle.hourmeter"].with_context(active_test=False).browse(linea.hourmeter_id)

    def _vaciar(self, registros):
        self.env.flush_all()
        self.env.cr.execute(f"UPDATE {registros._table} SET company_id = NULL WHERE id IN %s", [tuple(registros.ids)])
        self.env.invalidate_all()

    def _foto(self, registros):
        self.env.flush_all()
        self.env.cr.execute(
            f"SELECT id, date, value, folio, vehicle_id, binnacle_id, write_date, write_uid FROM {registros._table} "
            "WHERE id IN %s ORDER BY id", [tuple(registros.ids)])
        return self.env.cr.fetchall()

    # Bitácora

    def test_bitacora_siempre_toma_la_de_la_tarea(self):
        for enviada in ({}, {"company_id": 0}, {"company_id": False}, {"company_id": self.empresa_b.id}):
            with self.subTest(enviada):
                linea = self._bitacora(self.tarea_b, self.unidad_b, self.dos, **enviada)
                self.assertEqual(linea.company_id, self.empresa_b)
        with self.assertLogs(REGISTRO, "WARNING"):
            linea = self._bitacora(self.tarea_b, self.unidad_b, self.dos, company_id=self.empresa_a.id)
        self.assertEqual(linea.company_id, self.empresa_b)

    def test_bitacora_de_tarea_sin_empresa(self):
        crear = lambda **v: self._bitacora(self.tarea_sin, self.unidad_a, self.dos, **v).company_id  # noqa: E731
        self.assertFalse(self.tarea_sin.company_id)
        # Nada que consultar: la activa; si la app la envía, la enviada.
        self.assertEqual(crear(), self.empresa_a)
        self.assertEqual(crear(company_id=self.empresa_b.id), self.empresa_b)
        # Después el pedido, y antes que él, el proyecto.
        self.env.flush_all()
        self.env.cr.execute("UPDATE project_task SET sale_order_id = %s WHERE id = %s",
                            [self.pedido_otra_empresa.id, self.tarea_sin.id])
        self.env.invalidate_all()
        self.assertEqual(crear(), self.empresa_b)
        self.env.cr.execute("UPDATE project_project SET company_id = %s WHERE id = %s",
                            [self.empresa_a.id, self.tarea_sin.project_id.id])
        self.env.invalidate_all()
        self.assertFalse(self.tarea_sin.company_id)
        self.assertEqual(crear(company_id=False), self.empresa_a)

    def test_bitacora_no_se_puede_vaciar(self):
        linea = self._bitacora(self.tarea, self.unidad_a)
        for vacia in (False, 0, None):
            with self.assertRaises(ValidationError):
                linea.write({"company_id": vacia})
            with self.assertRaises(ValidationError):
                self.tarea.write({"binnacle_ids": [Command.update(linea.id, {"company_id": vacia})]})
        with mute_logger(REGISTRO):
            linea.write({"company_id": self.empresa_b.id})
        self.assertEqual(linea.company_id, self.empresa_a, "Manda la tarea")

    def test_bitacora_varias_a_la_vez(self):
        valores = [self._valores_bitacora(self.tarea, self.unidad_a, folio="F-%s" % n) for n in range(3)]
        lineas = self.env["project.binnacle"].with_user(self.dos).create(valores)
        self.assertEqual(lineas._name, "project.binnacle")
        self.assertEqual(lineas.mapped("folio"), ["F-0", "F-1", "F-2"])
        self.assertEqual(lineas.company_id, self.empresa_a)

    def test_bitacora_desde_la_tarea(self):
        valores = self._valores_bitacora(self.tarea_b, self.unidad_b)
        valores.pop("parent_id")
        self.tarea_b.with_user(self.dos).write({"binnacle_ids": [Command.create(valores)]})
        self.assertEqual(self.tarea_b.binnacle_ids.company_id, self.empresa_b)
        self.assertEqual(self._diesel(self.tarea_b.binnacle_ids).task_id, self.tarea_b)

    def test_editar_una_anterior_sin_empresa(self):
        linea = self._bitacora(self.tarea_sin, self.unidad_a)
        lecturas = [self._diesel(linea), self._horometro(linea)]
        self._vaciar(linea)
        self.assertFalse(linea.company_id)
        valores = [(r.date, r.value, r.folio) for r in lecturas]
        linea.write({"comment": "Corregida"})
        linea.write({"comment": "Corregida", "company_id": False})
        self.assertFalse(linea.company_id, "El sistema no adivina")
        self.assertEqual([(r.date, r.value, r.folio) for r in lecturas], valores)
        # Asignarla a mano no toca nada de lo que generó.
        antes = [self._foto(r) for r in lecturas]
        linea.with_user(self.dos).write({"company_id": self.empresa_b.id})
        self.assertEqual(linea.company_id, self.empresa_b)
        self.assertEqual([self._foto(r) for r in lecturas], antes)

    def test_asignar_a_varias_desde_la_lista(self):
        lineas = self._bitacora(self.tarea_sin, self.unidad_a) + self._bitacora(self.tarea_sin, self.unidad_a)
        self._vaciar(lineas)
        lineas.write({"company_id": self.empresa_b.id})
        self.assertEqual(lineas.company_id, self.empresa_b)

    def test_la_bitacora_sigue_a_la_tarea(self):
        linea = self._bitacora(self.tarea_sin, self.unidad_a)
        antes = self._foto(self._diesel(linea)), self._foto(self._horometro(linea))
        self.tarea_sin.company_id = self.empresa_b
        self.assertEqual(linea.company_id, self.empresa_b)
        self.assertEqual((self._foto(self._diesel(linea)), self._foto(self._horometro(linea))), antes)
        self.assertEqual(self._diesel(linea).company_id, self.empresa_a)
        self.tarea_sin.company_id = False
        self.assertEqual(linea.company_id, self.empresa_b, "Nunca queda vacía")

    def test_write_y_unlink_conservan_su_marca(self):
        # Sin @api.model, las apps podrían modificar y borrar bitácoras con sus ids.
        Bitacora = type(self.env["project.binnacle"])
        self.assertEqual((Bitacora.write._api, Bitacora.unlink._api), ("model", "model"))

    # Diésel y horómetro

    def test_diesel_toma_la_empresa_correcta(self):
        activa_b = self.dos.with_company(self.empresa_b)
        for modelo in ("fleet.vehicle.gas", "fleet.vehicle.hourmeter"):
            with self.subTest(modelo):
                M = self.env[modelo].with_user(self.dos).with_context(allowed_company_ids=self.empresas[::-1].ids)
                self.assertEqual(M.env.company, activa_b.env.company)
                crear = lambda unidad, **v: M.create({"vehicle_id": unidad.id, "value": 5, **v}).company_id  # noqa: E731, B023
                self.assertEqual(crear(self.unidad_a), self.empresa_a)
                self.assertEqual(crear(self.unidad_a, company_id=self.empresa_b.id), self.empresa_a)
                self.assertEqual(crear(self.unidad_sin), self.empresa_b, "Sin nada que consultar, la activa")
                self.assertEqual(M.with_context(default_vehicle_id=self.unidad_a.id).create({"value": 5}).company_id,
                                 self.empresa_a)

    def test_diesel_desde_la_ficha_de_la_unidad(self):
        self.unidad_b.with_user(self.dos).write({"gas": 40, "hourmeter": 900})
        for modelo in ("fleet.vehicle.gas", "fleet.vehicle.hourmeter"):
            registro = self.env[modelo].search([("vehicle_id", "=", self.unidad_b.id)])
            self.assertEqual((len(registro), registro.company_id), (1, self.empresa_b))

    def test_caso_cruzado_guarda_ambas_empresas(self):
        cruzada = self._bitacora(self.tarea_b, self.unidad_a)
        normal = self._bitacora(self.tarea, self.unidad_a)
        diesel = self._diesel(cruzada)
        self.assertEqual(
            (diesel.company_id, diesel.vehicle_company_id, diesel.task_company_id, diesel.task_id),
            (self.empresa_a, self.empresa_a, self.empresa_b, self.tarea_b))
        self.assertEqual(self._horometro(cruzada).company_id, self.empresa_a)
        self.assertEqual(cruzada.company_id, self.empresa_b)
        for registro, otro in ((cruzada, normal), (diesel, self._diesel(normal))):
            Modelo = registro.browse()
            self.assertTrue(registro.empresa_cruzada)
            self.assertFalse(otro.empresa_cruzada)
            self.assertIn(registro, Modelo.search([("empresa_cruzada", "=", True)]))
            self.assertNotIn(otro, Modelo.search([("empresa_cruzada", "=", True)]))
            self.assertIn(otro, Modelo.search([("empresa_cruzada", "=", False)]))

    def test_unidad_sin_empresa_toma_la_tarea(self):
        linea = self._bitacora(self.tarea_b, self.unidad_sin, self.dos)
        self.assertEqual(self._diesel(linea).company_id, self.empresa_b)
        self.assertEqual(self._horometro(linea).company_id, self.empresa_b)

    def test_la_unidad_cambia_de_empresa(self):
        linea = self._bitacora(self.tarea, self.unidad_a)
        self.unidad_a.company_id = self.empresa_b
        linea.write({"comment": "Editada después del cambio"})
        self.assertEqual(self._diesel(linea).company_id, self.empresa_a)
        self.assertEqual(self._diesel(linea).vehicle_company_id, self.empresa_a)
        self.assertEqual(self._horometro(linea).company_id, self.empresa_a)

    def test_corregir_la_unidad_del_registro(self):
        for modelo in ("fleet.vehicle.gas", "fleet.vehicle.hourmeter"):
            registro = self.env[modelo].create({"vehicle_id": self.unidad_a.id, "value": 5})
            registro.vehicle_id = self.unidad_b
            self.assertEqual(registro.company_id, self.empresa_b)
            with self.assertRaises(ValidationError):
                registro.company_id = False

    # Instalación sobre registros existentes

    def test_llenado_de_existentes(self):
        cruzada = self._bitacora(self.tarea_b, self.unidad_a)
        por_tarea = self._bitacora(self.tarea_b, self.unidad_sin)
        ambigua = self._bitacora(self.tarea_sin, self.unidad_sin)
        esperado = {cruzada: self.empresa_a, por_tarea: self.empresa_b, ambigua: self.env["res.company"]}
        for buscar in (self._diesel, self._horometro):
            registros = buscar(cruzada) + buscar(por_tarea) + buscar(ambigua)
            self._vaciar(registros)
            antes = self._foto(registros)
            post_init_hook(self.env)
            self.assertEqual(self._foto(registros), antes, "No cambian fechas, valores, folios ni quién los modificó")
            for linea, empresa in esperado.items():
                self.assertEqual(buscar(linea).company_id, empresa)
            self.assertIn(buscar(ambigua), registros.search([("company_id", "=", False)]))
        diesel = self._diesel(cruzada)
        self.assertEqual((diesel.task_id, diesel.task_company_id), (self.tarea_b, self.empresa_b))

    def test_registro_de_dos_bitacoras_de_empresas_distintas(self):
        uno, otro = self._bitacora(self.tarea, self.unidad_sin), self._bitacora(self.tarea_b, self.unidad_sin)
        diesel = self._diesel(uno)
        self.env.flush_all()
        self.env.cr.execute("UPDATE project_binnacle SET gas_id = %s WHERE id = %s", [diesel.id, otro.id])
        self._vaciar(diesel)
        post_init_hook(self.env)
        self.assertFalse(diesel.company_id)

    def test_no_se_instala_sobre_un_campo_ajeno(self):
        # Con el módulo instalado, el campo existe: es lo mismo que encontrar uno ajeno.
        with self.assertRaises(UserError):
            pre_init_hook(self.env)
