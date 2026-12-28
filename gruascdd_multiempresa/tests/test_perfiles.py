from io import BytesIO
from zipfile import ZipFile

from lxml import etree

from odoo import Command
from odoo.addons.base.models.ir_qweb import QWebException
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval

from .common import PERFILES, DatosMultiempresa

CALLAR = ("odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule",
          "odoo.addons.simplify_access_management.models.ir_model_access", "odoo.models")
CATALOGOS = {
    "fleet.services.config": {"name": "Lista ficticia"},
    "fleet.service.checklist": {"name": "Elemento ficticio"},
    "fleet.failure.config": {"name": "Falla ficticia"},
}


class DatosPerfiles(DatosMultiempresa):

    @classmethod
    def preparar_datos(cls):
        super().preparar_datos()
        cls.usuarios = {
            perfil: cls._usuario(perfil + "_ficticio", [cls.env.ref("gruascdd_multiempresa.perfil_" + perfil).id])
            for perfil in PERFILES
        }
        # Como trabaja hoy una persona: Proyecto y administrador de Flota.
        cls.sin_perfil = cls._usuario("sin_perfil_ficticio", (
            cls.env.ref("base.group_user") + cls.env.ref("project.group_project_user")
            + cls.env.ref("fleet.fleet_group_manager")).ids)
        cls._dar_empresas(cls.sin_perfil, cls.empresas)
        # Una segunda bitácora: gruascdd falla al borrar la última de una tarea.
        cls._bitacora(cls.tarea, cls.unidad_a)
        cls._bitacora(cls.tarea_b, cls.unidad_b)

    def _casos(self, tarea=None, unidad=None):
        """Un registro de cada tipo cubierto, con lo necesario para crear otro y editarlo."""
        tarea, unidad = tarea or self.tarea, unidad or self.unidad_a
        linea = self._bitacora(tarea, unidad)
        servicio = {"vehicle_id": unidad.id, "service_type_id": self.tipo_falla.id, "ubicacion": "Patio"}
        nuevo_servicio = self.env["fleet.vehicle.log.services"].create(servicio)
        lectura = {"vehicle_id": unidad.id, "value": 5}
        return {
            "tarea": (self.env["project.task"].create({"name": "Otra", "project_id": tarea.project_id.id}),
                      {"name": "Nueva", "project_id": tarea.project_id.id}, {"name": "Editada"}),
            "bitacora": (linea, self._valores_bitacora(tarea, unidad), {"comment": "Editada"}),
            "diesel": (self.env["fleet.vehicle.gas"].create(lectura), lectura, {"value": 6}),
            "horometro": (self.env["fleet.vehicle.hourmeter"].create(lectura), lectura, {"value": 6}),
            "odometro": (self.env["fleet.vehicle.odometer"].create(lectura), lectura, {"value": 6}),
            "servicio": (nuevo_servicio, servicio, {"ubicacion": "Editada"}),
            "falla": (self.env["fleet.vehicle.failure.list"].create({"parent_id": nuevo_servicio.id}),
                      {"parent_id": nuevo_servicio.id}, {"description": "Editada"}),
        }

    def _puede(self, funcion):
        """True si se permite. Lo hecho se deshace para no afectar al caso siguiente."""
        self.env.flush_all()
        punto = self.env.cr.savepoint(flush=False)
        try:
            with mute_logger(*CALLAR):
                funcion()
                self.env.flush_all()
            return True
        except AccessError:
            return False
        finally:
            self.env.clear()
            punto.close(rollback=True)

    def _crea(self, registro, valores, usuario):
        return self._puede(lambda: registro.browse().with_user(usuario).create(dict(valores)))

    def _edita(self, registro, valores, usuario):
        return self._puede(lambda: registro.with_user(usuario).write(dict(valores)))


@tagged("post_install", "-at_install")
class TestPerfiles(TransactionCase, DatosPerfiles):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def test_nadie_recibe_perfil_al_instalar(self):
        ficticios = self.env["res.users"].union(*self.usuarios.values())
        for perfil in PERFILES:
            grupo = self.env.ref("gruascdd_multiempresa.perfil_" + perfil)
            con_perfil = grupo.users - ficticios
            if con_perfil:
                self.skipTest("Esta base ya tiene perfiles asignados")

    def test_leer_crear_y_editar(self):
        for nombre, (registro, nuevos, cambios) in self._casos().items():
            for perfil, usuario in self.usuarios.items():
                with self.subTest(nombre, perfil=perfil):
                    self.assertTrue(registro.with_user(usuario).search_count([("id", "=", registro.id)]))
                    self.assertEqual(self._crea(registro, nuevos, usuario), perfil != "consulta")
                    self.assertEqual(self._edita(registro, cambios, usuario), perfil != "consulta")

    def test_abre_tarea_con_empleados_sin_ver_su_nomina(self):
        self.tarea.employee_ids = self.empleado
        for perfil, usuario in self.usuarios.items():
            with self.subTest(perfil=perfil):
                self.env.invalidate_all()
                datos = self.tarea.with_user(usuario).web_read({"employee_ids": {"fields": {"display_name": {}}}})
                self.assertEqual(datos[0]["employee_ids"][0]["display_name"], self.empleado.name)
                for campo in ("rfc", "no_cuenta"):
                    self.env.invalidate_all()
                    with self.assertRaises(AccessError):
                        self.empleado.with_user(usuario).read([campo])
                    with self.assertRaises(AccessError):
                        self.empleado.with_user(usuario)[campo]

    def test_consulta_manda_sobre_otros_grupos(self):
        consulta = self.usuarios["consulta"]
        casos = self._casos()
        for grupo in ("fleet.fleet_group_manager", "project.group_project_manager", "industry_fsm.group_fsm_manager"):
            consulta.groups_id = [Command.link(self.env.ref(grupo).id)]
            self._rechaza_todo(casos, consulta, grupo)
            consulta.groups_id = [Command.unlink(self.env.ref(grupo).id)]

    def _rechaza_todo(self, casos, usuario, etiqueta):
        for nombre, (registro, nuevos, cambios) in casos.items():
            with self.subTest(nombre, con=etiqueta):
                self.assertFalse(self._crea(registro, nuevos, usuario))
                self.assertFalse(self._edita(registro, cambios, usuario))
                self.assertFalse(self._puede(lambda: registro.with_user(usuario).unlink()))  # noqa: B023

    def test_consulta_manda_sobre_access_studio(self):
        if "access.management" not in self.env:
            self.skipTest("simplify_access_management no está instalado")
        self._simular_peticion()
        for nombre, caso in self._casos().items():
            self._filtro_access_studio(self.usuarios["consulta"], caso[0]._name, "[]")
            self._rechaza_todo({nombre: caso}, self.usuarios["consulta"], "Access Studio")

    def test_consulta_no_importa_ni_captura_desde_la_tarea(self):
        consulta = self.usuarios["consulta"]
        Diesel = self.env["fleet.vehicle.gas"].with_user(consulta)
        antes = self.env["fleet.vehicle.gas"].search_count([])
        with mute_logger(*CALLAR):
            resultado = Diesel.load(["vehicle_id/.id", "value"], [[str(self.unidad_a.id), "9"]])
        self.assertFalse(resultado["ids"])
        self.assertTrue(resultado["messages"])
        self.assertEqual(self.env["fleet.vehicle.gas"].search_count([]), antes)
        valores = self._valores_bitacora(self.tarea, self.unidad_a)
        self.assertFalse(self._puede(lambda: self.tarea.with_user(consulta).write(
            {"binnacle_ids": [Command.create(valores)]})))
        # Sin la revisión previa, gruascdd dejaría lecturas creadas con sudo().
        with self.assertRaises(AccessError):
            self.env["project.binnacle"].with_user(consulta).create(valores)
        self.assertEqual(self.env["fleet.vehicle.gas"].search_count([]), antes)

    def test_consulta_si_puede_comentar(self):
        mensaje = self.tarea.with_user(self.usuarios["consulta"]).message_post(body="Comentario")
        self.assertIn(mensaje, self.tarea.message_ids)

    def test_ve_todas_las_unidades_de_su_empresa(self):
        for usuario in self.usuarios.values():
            unidades = self.env["fleet.vehicle"].with_user(usuario).search([])
            self.assertIn(self.unidad_a, unidades)
            self.assertNotIn(self.unidad_b, unidades)

    def test_catalogos(self):
        for modelo, valores in CATALOGOS.items():
            registro = self.env[modelo].create(valores)
            for usuario in [*self.usuarios.values(), self.sin_perfil]:
                espera = usuario in (self.usuarios["administrador"], self.sin_perfil)
                with self.subTest(modelo, usuario=usuario.login):
                    self.assertEqual(self._crea(registro, valores, usuario), espera)
                    self.assertEqual(self._edita(registro, {"name": "Editado"}, usuario), espera)
                    self.assertEqual(self._puede(lambda: registro.with_user(usuario).unlink()), espera)  # noqa: B023

    def test_sin_perfil_trabaja_igual_que_hoy(self):
        for nombre, (registro, nuevos, cambios) in self._casos().items():
            with self.subTest(nombre):
                self.assertTrue(self._crea(registro, nuevos, self.sin_perfil))
                self.assertTrue(self._edita(registro, cambios, self.sin_perfil))
                self.assertTrue(self._puede(lambda: registro.with_user(self.sin_perfil).unlink()))  # noqa: B023

    def test_bajar_de_administrador_a_consulta(self):
        usuario = self.usuarios["administrador"]
        ref = lambda nombre: self.env.ref("gruascdd_multiempresa.perfil_" + nombre).id  # noqa: E731
        usuario.write({"groups_id": [
            *(Command.unlink(ref(p)) for p in ("administrador", "supervisor", "operador")),
            Command.link(ref("consulta")),
        ]})
        self.assertTrue(usuario.has_group("fleet.fleet_group_manager"), "Odoo conserva los grupos incluidos")
        self._rechaza_todo(self._casos(), usuario, "antes Administrador")
        self.assertIn(usuario, self._filtrar("grupos_sobre_perfil"))

    def _filtrar(self, nombre):
        vista = self.env.ref("gruascdd_multiempresa.view_users_search")
        dominio = etree.fromstring(vista.arch_db).xpath("//filter[@name='%s']/@domain" % nombre)[0]
        return self.env["res.users"].search(safe_eval(dominio))

    def test_filtros_de_usuarios(self):
        sin_perfil = self._filtrar("internos_sin_perfil")
        self.assertIn(self.sin_perfil, sin_perfil)
        self.assertFalse(sin_perfil & self.env["res.users"].union(*self.usuarios.values()))
        self.assertFalse(sin_perfil.filtered("share"))
        por_encima = self._filtrar("grupos_sobre_perfil")
        self.assertFalse(por_encima & self.env["res.users"].union(*self.usuarios.values()))
        self.usuarios["operador"].groups_id = [Command.link(self.env.ref("project.group_project_manager").id)]
        self.assertIn(self.usuarios["operador"], self._filtrar("grupos_sobre_perfil"))

    def test_un_solo_perfil_en_la_ficha(self):
        self._simular_peticion()
        campos = self.env["res.users"].fields_get()
        ids = {p: self.env.ref("gruascdd_multiempresa.perfil_" + p).id for p in PERFILES}
        seleccion = [c for n, c in campos.items() if n.startswith("sel_groups_") and str(ids["consulta"]) in n]
        self.assertEqual(len(seleccion), 1)
        self.assertEqual([v for v, _e in seleccion[0]["selection"] if v], [ids[p] for p in PERFILES])

    # Escrituras indirectas

    def test_pedido_con_tarea(self):
        ventas = self.env.ref("sales_team.group_sale_salesman_all_leads").id
        self.empresa_a.gruas_exigir_perfil = True
        pedido = self.pedido_con_tarea
        self.assertTrue(pedido.tasks_ids)
        for usuario in (self.usuarios["consulta"], self.sin_perfil):
            with self.subTest(usuario.login):
                usuario.groups_id = [Command.link(ventas)]
                self.tarea.allocated_hours = 1
                antes = self.tarea.read(["name", "stage_id", "description", "pozo", "active"])
                pedido.with_user(usuario).write({
                    "note": "Guardado", "order_line": [Command.update(pedido.order_line[0].id, {"product_uom_qty": 4})]})
                self.assertEqual(self.tarea.allocated_hours, sum(pedido.order_line.mapped("product_uom_qty")))
                self.assertEqual(self.tarea.read(["name", "stage_id", "description", "pozo", "active"]), antes)
                # El permiso termina al guardar y no se puede pedir desde fuera.
                self.assertFalse(self._edita(self.tarea, {"allocated_hours": 9}, usuario))
                self.assertFalse(self._puede(lambda: self.tarea.with_user(usuario).with_context(  # noqa: B023
                    **{"gruascdd_multiempresa.horas_del_pedido": self.tarea.ids}).write({"allocated_hours": 9})))

    def test_confirmar_y_facturar(self):
        usuario = self.usuarios["consulta"]
        usuario.groups_id = [Command.link(self.env.ref(g).id) for g in (
            "sales_team.group_sale_salesman_all_leads", "account.group_account_invoice")]
        self.producto.with_company(self.empresa_a).write({"service_tracking": "task_global_project", "project_id": self.proyecto.id,
                             "invoice_policy": "order"})
        pedido = self._pedido(self.empresa_a)
        pedido.with_user(usuario).action_confirm()
        self.assertEqual(pedido.state, "sale")
        self.assertTrue(self.env["project.task"].search([("name", "=like", pedido.name + " :%")]))

    # Reporte diario

    def _imprimir(self, usuario, tarea):
        asistente = self.env["dayli.operations.report.wizard"].with_user(usuario).with_context(active_id=tarea.id)
        asistente.create({"start_date": "2026-11-30", "end_date": "2026-12-02"}).action_print_report()
        self.env.flush_all()
        self.env.invalidate_all()
        html = self.env["ir.actions.report"].with_user(usuario)._render_qweb_html(
            "gruascdd_report.sale_order_cdd_template_report_task", tarea.ids)[0].decode()
        self.assertFalse(tarea.end_date_w)
        return html

    def test_imprimir_reporte_diario(self):
        for perfil, usuario in self.usuarios.items():
            with self.subTest(perfil):
                self.assertFalse(usuario.has_group("sales_team.group_sale_salesman"))
                html = self._imprimir(usuario, self.tarea)
                self.assertIn(self.pedido_con_tarea.name, html)
                self.assertIn("FIC-1", html)
        # No abre los pedidos: solo se imprime el nombre.
        if not self.env["sale.order"].with_user(self.usuarios["consulta"]).check_access_rights("read", False):
            self.assertFalse(self._puede(lambda: self.pedido_con_tarea.with_user(
                self.usuarios["consulta"]).read(["amount_total"])))

    def test_imprimir_servicio_cruzado(self):
        proyecto = self.env["project.project"].create({"name": "Cruzado", "company_id": self.empresa_b.id})
        tarea = self.env["project.task"].create({"name": "Cruzada", "project_id": proyecto.id})
        linea = self._bitacora(tarea, self.unidad_a)
        usuario = self.usuarios["consulta"]
        self._dar_empresas(usuario, self.empresa_b)
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(self._puede(lambda: linea.with_user(usuario).vehicle_id.license_plate))
        self.assertIn("FIC-1", self._imprimir(usuario, tarea))
        self._dar_empresas(usuario, self.empresas)
        self.assertIn("FIC-1", self._imprimir(usuario, tarea))

    def test_no_imprime_lo_que_no_puede_leer(self):
        with self.assertRaises(QWebException) as error:
            self._imprimir(self.usuarios["consulta"], self.tarea_b)
        self.assertIsInstance(error.exception.__cause__ or error.exception.__context__, AccessError)
        self.assertFalse(self._puede(lambda: self.tarea_b.with_user(self.usuarios["consulta"]).reset_binnacle_ids()))

    def test_excel_con_servicio_cruzado(self):
        for modelo, campo in (("project.task", "x_studio_contrato"), ("fleet.vehicle", "x_studio_numero_economico")):
            if campo not in self.env[modelo]._fields:
                self.env["ir.model.fields"].create({
                    "name": campo, "model_id": self.env["ir.model"]._get_id(modelo), "ttype": "char",
                    "field_description": campo})
        pedido, tarea = self.pedido_otra_empresa, self.tarea_b
        pedido.write({"state": "sale"})
        self._bitacora(tarea, self.unidad_a)
        self.unidad_a["x_studio_numero_economico"] = "ECO-1"
        usuario = self.usuarios["consulta"]
        usuario.groups_id = [Command.link(self.env.ref("sales_team.group_sale_salesman_all_leads").id)]
        self._dar_empresas(usuario, self.empresa_b)
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(self._puede(lambda: self.unidad_a.with_user(usuario).x_studio_numero_economico))
        opciones = {"options": '{"type_filtered": "all", "date_filtered_init": false, "date_filtered_end": false}'}
        contenido, tipo = self.env["report.project.task.xlsx"].with_user(usuario).with_context(
            active_model="sale.order").create_xlsx_report(pedido.ids, opciones)
        self.assertEqual(tipo, "xlsx")
        with ZipFile(BytesIO(contenido)) as libro:
            self.assertIn("ECO-1", libro.read("xl/sharedStrings.xml").decode())


@tagged("post_install", "-at_install")
class TestExigirPerfil(TransactionCase, DatosPerfiles):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def test_solo_en_la_empresa_que_la_enciende(self):
        de_a, de_b = self._casos(), self._casos(self.tarea_b, self.unidad_b)
        self.empresa_b.gruas_exigir_perfil = True
        for nombre in de_a:
            for casos, espera in ((de_a, True), (de_b, False)):
                registro, nuevos, cambios = casos[nombre]
                with self.subTest(nombre, permitido=espera):
                    self.assertTrue(registro.with_user(self.sin_perfil).with_context(
                        allowed_company_ids=self.empresas.ids).search_count([("id", "=", registro.id)]))
                    usuario = registro.with_context(allowed_company_ids=self.empresas.ids)
                    self.assertEqual(self._crea(usuario, nuevos, self.sin_perfil), espera)
                    self.assertEqual(self._edita(usuario, cambios, self.sin_perfil), espera)
                    self.assertEqual(self._puede(lambda: usuario.with_user(self.sin_perfil).unlink()), espera)  # noqa: B023

    def test_con_perfil_operador_trabaja(self):
        self.empresa_a.gruas_exigir_perfil = True
        for nombre, (registro, nuevos, cambios) in self._casos().items():
            with self.subTest(nombre):
                self.assertTrue(self._crea(registro, nuevos, self.usuarios["operador"]))
                self.assertTrue(self._edita(registro, cambios, self.usuarios["operador"]))

    def test_no_se_puede_llevar_un_registro_a_esa_empresa(self):
        self.empresa_b.gruas_exigir_perfil = True
        activas = {"allowed_company_ids": self.empresas.ids}
        self.assertFalse(self._edita(self.unidad_a.with_context(**activas), {"company_id": self.empresa_b.id}, self.sin_perfil))
        diesel = self.env["fleet.vehicle.gas"].create({"vehicle_id": self.unidad_a.id, "value": 1})
        self.assertFalse(self._edita(diesel.with_context(**activas), {"vehicle_id": self.unidad_b.id}, self.sin_perfil))

    def test_pendientes_personales(self):
        self.empresa_a.gruas_exigir_perfil = True
        pendiente = self.env["project.task"].with_user(self.sin_perfil).create({
            "name": "Personal", "project_id": False, "user_ids": [Command.set(self.sin_perfil.ids)]})
        pendiente.write({"name": "Editado"})
        # Pasarlo a un proyecto ya no es personal.
        self.assertFalse(self._edita(pendiente, {"project_id": self.proyecto.id}, self.sin_perfil))
        pendiente.unlink()

    def test_portal_no_se_revisa(self):
        self.empresa_a.gruas_exigir_perfil = True
        portal = self._usuario("portal_ficticio", [self.env.ref("base.group_portal").id])
        self.assertFalse(self.tarea.with_user(portal)._perfil_motivo_registros("write"))

    def test_tareas_programadas(self):
        self.empresas.gruas_exigir_perfil = True
        accion = {
            "name": "Prueba", "model_id": self.env["ir.model"]._get_id("fleet.vehicle.gas"), "state": "code",
            "code": "model.create({'vehicle_id': %s, 'value': 77})" % self.unidad_a.id,
            "interval_number": 1, "interval_type": "days",
        }
        for usuario, espera in ((self.env.ref("base.user_root"), True), (self.sin_perfil, False),
                                (self.usuarios["operador"], True)):
            with self.subTest(usuario.login):
                tarea = self.env["ir.cron"].create({**accion, "user_id": usuario.id})
                # Igual que ir.cron._callback: la acción corre con el usuario de la tarea programada.
                correr = tarea.ir_actions_server_id.with_user(usuario)
                self.assertEqual(self._puede(correr.run), espera)
