from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .common import GRUPO, DatosAcceso


@tagged("post_install", "-at_install")
class TestPermisos(TransactionCase, DatosAcceso):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def _m(self, modelo, usuario=None):
        return self.env[modelo].with_user(usuario or self.app)

    def _servicio(self, **valores):
        return self._m("fleet.vehicle.log.services").create({
            "vehicle_id": self.unidad.id, "service_type_id": self.tipo_falla.id, "ubicacion": "Patio", **valores,
        })

    def _rechaza(self, funcion):
        self.env.invalidate_all()
        with mute_logger("odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule"), \
                self.assertRaises(AccessError):
            funcion()

    # Grupo

    def test_grupo_no_se_hereda(self):
        grupo = self.env.ref(GRUPO)
        self.assertFalse(grupo.implied_ids)
        self.assertFalse(self.env["res.groups"].search([("implied_ids", "in", grupo.ids)]))

    # Lo que las apps sí hacen (tabla de la sección 3.7)

    def test_empleados(self):
        campos = ["no_empleado", "display_name", "type_employee", "work_email", "company_id"]
        filtro = [["company_id", "=", self.empresa_a.id], ["type_employee", "!=", False]]
        filas = self._m("hr.employee").search_read(filtro, campos)
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]["no_empleado"], filas[0]["type_employee"]), ("F-001", "gruero"))
        self.assertEqual(self._m("hr.employee").search_count([("no_empleado", "=", "F-001")]), 1)

    def test_tareas_proyectos_y_etapas(self):
        etapa = self.env["project.task.type"].create({"name": "In Progress", "project_ids": self.proyecto.ids})
        self.tarea.stage_id = etapa
        self.env.flush_all()
        self.env.invalidate_all()
        # Mismos filtros y campos que piden las apps de Servicio Externo.
        filas = self._m("project.task").search_read(
            [["employee_ids", "in", self.empleado.ids], ["stage_id", "in", ["In Progress"]],
             ["company_id", "=", self.empresa_a.id]],
            ["id", "display_name", "allocated_hours", "name", "stage_id", "sale_order_id", "employee_ids",
             "partner_id", "planned_date_begin", "date_deadline", "description", "access_warning", "sequence"])
        self.assertEqual([f["id"] for f in filas], self.tarea.ids)
        self.assertEqual(filas[0]["employee_ids"], self.empleado.ids)
        self.assertEqual(filas[0]["sale_order_id"][0], self.pedido_con_tarea.id)
        tarea = self._m("project.task").browse(self.tarea.id)
        tarea.write({"description": "Nueva descripción"})
        self._m("project.project").browse(self.proyecto.id).read(["name"])
        self._m("project.task.type").search_read([], ["name"])

    def test_lineas_de_pedido(self):
        L = self._m("sale.order.line")
        filas = L.search_read([["order_id", "=", self.pedido_con_tarea.id]], ["product_id", "name"])
        self.assertEqual(len(filas), 2, "Deben llegar todas las líneas, no solo la que generó la tarea")
        self.assertEqual(filas[0]["product_id"][0], self.producto.id)
        self.assertEqual(L.search_count([("order_id", "=", self.pedido_tarea_en_linea.id)]), 2)
        self.assertFalse(L.search([("order_id", "=", self.pedido_sin_tarea.id)]))
        self.assertFalse(L.search([("order_id", "=", self.pedido_otra_empresa.id)]))
        self._rechaza(lambda: L.browse(self.pedido_sin_tarea.order_line.ids).read(["name"]))

    def test_bitacora_crea_lecturas(self):
        B = self._m("project.binnacle")
        B.create({
            "parent_id": self.tarea.id, "product_id": self.producto.id, "vehicle_id": self.unidad.id,
            "date_init": "2027-01-05 14:00:00", "date_end": "2027-01-05 20:00:00", "folio": "FIC-1",
            "odometer_init": 1, "odometer_end": 10, "hourmeter_init": 1, "hourmeter_end": 5,
            "gasolina": 20, "gruero_id": self.empleado.id, "origen": "tablet",
        })
        self.env.flush_all()
        self.env.invalidate_all()
        fila = B.search_read([["folio", "=", "FIC-1"]], [
            "parent_id", "product_id", "vehicle_id", "date_init", "date_end", "folio", "odometer_init", "odometer_end",
            "hourmeter_init", "hourmeter_end", "gruero_id", "ayudante_id", "delta"])[0]
        self.assertEqual(fila["gruero_id"], (self.empleado.id, "Empleado ficticio"))
        for modelo in ("fleet.vehicle.odometer", "fleet.vehicle.hourmeter", "fleet.vehicle.gas"):
            self.assertEqual(self.env[modelo].search_count([("folio", "=", "FIC-1")]), 1, modelo)

    def test_unidades(self):
        filas = self._m("fleet.vehicle").search_read(
            [["company_id", "=", self.empresa_a.id]], ["name", "hourmeter", "odometer", "category_id"])
        self.assertEqual(filas[0]["id"], self.unidad.id)

    def test_servicio_con_odometro_fallas_y_fotos(self):
        servicio = self._servicio(odometer=50, purchaser_employee_id=self.empleado.id) \
            if "purchaser_employee_id" in self.env["fleet.vehicle.log.services"]._fields else self._servicio(odometer=50)
        self.assertEqual(servicio.sudo().odometer_id.value, 50)
        self.assertNotIn(servicio.folio, (False, "New"))
        servicio.write({"descripcion_trabajo": "Hecho", "notes": "Nota", "folio_almacen": "A1", "state": "done"})
        servicio.read(["folio", "state", "hourmeter", "ubicacion", "service_type_id", "verification_list_ids"])
        self._m("fleet.service.type").search_read([], ["name", "mobile_enable", "min_photos"])
        self._m("fleet.service.checklist").search_read([], ["name"])

        config = self.env["fleet.failure.config"].create({"name": "Falla ficticia"})
        self._m("fleet.failure.config").search_read([], ["name"])
        falla = self._m("fleet.vehicle.failure.list").create({"parent_id": servicio.id, "failure": config.id})
        falla.write({"observaciones": "Revisada"})
        revision = self._m("fleet.vehicle.verification.list").create({"parent_id": servicio.id, "nombre": "Aceite"})
        revision.write({"observaciones": "Bien"})
        self._m("fleet.vehicle.binnacle.services").create({
            "parent_id": servicio.id, "date_init": "2027-01-05 14:00:00", "date_end": "2027-01-05 15:00:00",
        })

    def test_reemplazo_de_pdf(self):
        servicio = self._servicio()
        A = self._m("ir.attachment")
        datos = {"name": "reporte.pdf", "res_model": servicio._name, "res_id": servicio.id, "datas": b"JVBERi0="}
        anterior = A.create(datos)
        nuevo = A.create(datos)
        anterior.unlink()
        filtro = [("res_model", "=", servicio._name), ("res_id", "=", servicio.id), ("name", "=", "reporte.pdf")]
        self.assertEqual(A.search(filtro), nuevo)

    # Lo que debe rechazarse

    def test_datos_privados_del_empleado(self):
        E = self._m("hr.employee")
        for campo in ("no_cuenta", "rfc", "curp", "segurosocial", "private_email"):
            with self.subTest(campo):
                self._rechaza(lambda: E.search_read([], [campo]))
                self._rechaza(lambda: E.browse(self.empleado.id).read([campo]))
                self._rechaza(lambda: E.browse(self.empleado.id)[campo])
                self.env.invalidate_all()
                # Odoo responde "campo no válido" o "sin acceso"; nunca datos.
                try:
                    E.search_count([(campo, "!=", False)])
                except (AccessError, ValueError):
                    continue
                self.fail("Se pudo filtrar por un dato privado")

    def test_campos_de_empleado_solo_para_el_grupo(self):
        """Quien no es del grupo sigue sin leer, filtrar, ordenar ni agrupar por ellos."""
        for modelo in ("hr.employee", "hr.employee.public"):
            E = self._m(modelo, self.interno)
            E.search_read([], ["name"])
            for campo in ("no_empleado", "type_employee"):
                with self.subTest(modelo=modelo, campo=campo):
                    self._rechaza(lambda: E.search_read([], [campo]))
                    self._rechaza(lambda: E.search([(campo, "!=", False)]))
                    self._rechaza(lambda: E.search([], order=campo))
        P = self._m("hr.employee.public", self.interno)
        self._rechaza(lambda: P.read_group([], ["no_empleado"], ["no_empleado"]))
        self.assertNotIn("no_empleado", P.fields_get())

    def test_no_elimina_ni_configura(self):
        servicio = self._servicio(odometer=5)
        self._rechaza(servicio.unlink)
        lectura = servicio.sudo().odometer_id.with_user(self.app)
        self._rechaza(lectura.unlink)
        self._rechaza(lambda: lectura.write({"value": 1}))
        tipo = self._m("fleet.service.type").browse(self.tipo_falla.id)
        self._rechaza(lambda: tipo.write({"name": "x"}))
        linea = self._m("sale.order.line").browse(self.pedido_con_tarea.order_line[0].id)
        self._rechaza(lambda: linea.write({"price_unit": 1}))
        self._rechaza(linea.unlink)

    def test_usuarios(self):
        otro = self._m("res.users").browse(self.interno.id)
        self._rechaza(lambda: otro.write({"name": "x"}))
        yo = self._m("res.users").browse(self.app.id)
        self._rechaza(lambda: yo.write({"groups_id": [Command.link(self.env.ref("base.group_system").id)]}))

    def test_sin_el_grupo_no_hay_acceso(self):
        for modelo in ("sale.order.line", "fleet.vehicle.log.services", "fleet.service.type", "fleet.vehicle.odometer"):
            with self.subTest(modelo):
                self._rechaza(lambda: self._m(modelo, self.interno).search([]))
