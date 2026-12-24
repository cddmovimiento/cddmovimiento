import json

from odoo import Command
from odoo.addons.gruascdd_acceso_apps.tests.common import GRUPO
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .test_perfiles import CALLAR, DatosPerfiles


@tagged("post_install", "-at_install")
class TestConexionMultiempresa(HttpCase, DatosPerfiles):
    """Las mismas reglas con las llamadas de las apps: JSON-RPC, número de usuario y llave de API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()
        # Equivalente al usuario técnico de una app: Operador y "Acceso de apps".
        cls.app_operador = cls._usuario("app_operador_ficticio", [
            cls.env.ref("gruascdd_multiempresa.perfil_operador").id, cls.env.ref(GRUPO).id])
        cls.llaves = {
            usuario: cls.env["res.users.apikeys"].with_user(usuario)._generate(None, "ficticia")
            for usuario in [*cls.usuarios.values(), cls.sin_perfil, cls.app_operador]
        }

    def _llamar(self, usuario, modelo, metodo, *args, **kwargs):
        with mute_logger("odoo.http", *CALLAR):
            respuesta = self.url_open("/jsonrpc", headers={"Content-Type": "application/json"}, data=json.dumps({
                "jsonrpc": "2.0", "method": "call", "id": 1,
                "params": {"service": "object", "method": "execute_kw", "args": [
                    self.env.cr.dbname, usuario.id, self.llaves[usuario], modelo, metodo, list(args), kwargs]},
            }, default=str)).json()
        self.env.invalidate_all()
        return respuesta

    def _permitido(self, respuesta):
        if "error" in respuesta:
            self.assertEqual(respuesta["error"]["data"]["name"], "odoo.exceptions.AccessError", respuesta["error"])
            return False
        return True

    def test_matriz_por_perfil(self):
        casos = self._casos()
        orden = [*self.usuarios.items(), ("sin perfil", self.sin_perfil)]
        for perfil, usuario in orden:
            nivel = [p for p, _u in orden].index(perfil)
            for nombre, (registro, nuevos, cambios) in casos.items():
                modelo = registro._name
                with self.subTest(nombre, perfil=perfil):
                    leido = self._llamar(usuario, modelo, "search_read", [["id", "=", registro.id]], ["id"])
                    self.assertEqual(leido["result"], [{"id": registro.id}])
                    creado = self._llamar(usuario, modelo, "create", dict(nuevos))
                    self.assertEqual(self._permitido(creado), nivel != 0)
                    if nombre == "bitacora":
                        continue  # no se modifica ni elimina con sus ids; ver la prueba siguiente
                    editado = self._llamar(usuario, modelo, "write", registro.ids, dict(cambios))
                    self.assertEqual(self._permitido(editado), nivel != 0)
                    if nombre in ("tarea", "diesel", "horometro") and nivel != 3:
                        espera = nivel == 2 or (nivel == 4 and nombre == "tarea")
                        archivado = self._llamar(usuario, modelo, "action_archive", registro.ids)
                        self.assertEqual(self._permitido(archivado), espera)
                        registro.sudo().active = True
                    # Se elimina el que creó cada quien, para conservar el del caso.
                    objetivo = [creado["result"]] if nivel else registro.ids
                    eliminado = self._llamar(usuario, modelo, "unlink", objetivo)
                    self.assertEqual(self._permitido(eliminado), nivel >= 3 or (nombre == "falla" and nivel > 0))

    def test_bitacora_no_se_modifica_con_sus_ids(self):
        """Igual que antes del módulo: las apps solo leen y crean bitácoras."""
        linea = self._bitacora(self.tarea, self.unidad_a)
        for usuario in (self.sin_perfil, self.app_operador, self.usuarios["administrador"]):
            for metodo, args in (("write", [linea.ids, {"comment": "x"}]), ("unlink", [linea.ids])):
                self.assertIn("error", self._llamar(usuario, "project.binnacle", metodo, *args))
        self.assertTrue(linea.exists())
        self.assertFalse(linea.comment)
        # Por la tarea sí, con el perfil que corresponda; la empresa no se puede vaciar.
        vaciar = self._llamar(self.app_operador, "project.task", "write", self.tarea.ids,
                              {"binnacle_ids": [[1, linea.id, {"company_id": False}]]})
        self.assertEqual(vaciar["error"]["data"]["name"], "odoo.exceptions.ValidationError")
        quitar = {"binnacle_ids": [[2, linea.id, 0]]}
        self.assertFalse(self._permitido(
            self._llamar(self.app_operador, "project.task", "write", self.tarea.ids, quitar)))
        self.assertTrue(self._permitido(
            self._llamar(self.usuarios["administrador"], "project.task", "write", self.tarea.ids, quitar)))
        self.assertFalse(linea.exists())

    def test_bitacora_desde_las_apps(self):
        self._dar_empresas(self.app_operador, self.empresas)
        crear = lambda valores: self._llamar(self.app_operador, "project.binnacle", "create", valores)  # noqa: E731
        for enviada in ({}, {"company_id": 0}, {"company_id": self.empresa_b.id}, {"company_id": self.empresa_a.id}):
            with self.subTest(enviada), mute_logger("odoo.addons.gruascdd_multiempresa.models.registros_empresa"):
                nueva = crear(self._valores_bitacora(self.tarea_b, self.unidad_b, **enviada))["result"]
                self.assertEqual(self.env["project.binnacle"].browse(nueva).company_id, self.empresa_b)
        varias = crear([self._valores_bitacora(self.tarea_b, self.unidad_b, folio="F-%s" % n) for n in range(2)])
        self.assertEqual(len(varias["result"]), 2)
        # CDD Servicio Externo busca los folios por empresa.
        folios = self._llamar(self.app_operador, "project.binnacle", "search_read",
                              [["company_id", "=", self.empresa_b.id], ["folio", "=", "F-1"]], ["folio", "company_id"])
        self.assertTrue(folios["result"])

    def test_separacion(self):
        de_a, de_b = self._casos(), self._casos(self.tarea_b, self.unidad_b)
        self.env["ir.rule"].with_context(active_test=False).search(
            [("name", "=like", "Separación por empresa:%")]).active = True
        self._dar_empresas(self.app_operador, self.empresa_b)
        for nombre in de_a:
            propio, ajeno = de_b[nombre][0], de_a[nombre][0]
            with self.subTest(nombre):
                ids = [propio.id, ajeno.id]
                modelo = propio._name
                self.assertEqual(self._llamar(self.app_operador, modelo, "search", [["id", "in", ids]])["result"], propio.ids)
                self.assertEqual(self._llamar(self.app_operador, modelo, "search_count", [["id", "in", ids]])["result"], 1)
                self.assertFalse(self._permitido(self._llamar(self.app_operador, modelo, "read", ajeno.ids, ["id", "create_date"])))

    def test_exigir_perfil(self):
        self.empresa_a.gruas_exigir_perfil = True
        lectura = {"vehicle_id": self.unidad_a.id, "value": 5}
        self.assertFalse(self._permitido(self._llamar(self.sin_perfil, "fleet.vehicle.gas", "create", lectura)))
        self.assertTrue(self._permitido(self._llamar(self.app_operador, "fleet.vehicle.gas", "create", lectura)))
        bitacora = self._valores_bitacora(self.tarea, self.unidad_a)
        antes = self.env["fleet.vehicle.gas"].search_count([])
        self.assertFalse(self._permitido(self._llamar(self.sin_perfil, "project.binnacle", "create", bitacora)))
        self.assertEqual(self.env["fleet.vehicle.gas"].search_count([]), antes)
        self.assertTrue(self._permitido(self._llamar(self.app_operador, "project.binnacle", "create", bitacora)))

    def test_consulta_no_importa(self):
        for modelo, columnas, fila in (
            ("fleet.vehicle.gas", ["vehicle_id/.id", "value"], [str(self.unidad_a.id), "9"]),
            ("project.task", ["name", "project_id/.id"], ["Importada", str(self.proyecto.id)]),
        ):
            r = self._llamar(self.usuarios["consulta"], modelo, "load", columnas, [fila])
            self.assertFalse(r.get("result", {}).get("ids"))

    def test_app_reemplaza_el_pdf(self):
        self.empresa_a.write({"gruas_solo_admin_elimina": True, "gruas_exigir_perfil": True})
        servicio = self._llamar(self.app_operador, "fleet.vehicle.log.services", "create", {
            "vehicle_id": self.unidad_a.id, "service_type_id": self.tipo_falla.id, "ubicacion": "Patio", "odometer": 50,
        })["result"]
        pdf = {"name": "reporte.pdf", "datas": "JVBERi0x", "res_model": "fleet.vehicle.log.services", "res_id": servicio}
        anterior = self._llamar(self.app_operador, "ir.attachment", "create", pdf)["result"]
        nuevo = self._llamar(self.app_operador, "ir.attachment", "create", pdf)["result"]
        self.assertFalse(self._permitido(self._llamar(self.usuarios["consulta"], "ir.attachment", "unlink", [anterior])))
        self.assertTrue(self._permitido(self._llamar(self.app_operador, "ir.attachment", "unlink", [anterior])))
        quedan = self._llamar(self.app_operador, "ir.attachment", "search", [
            ["res_model", "=", "fleet.vehicle.log.services"], ["res_id", "=", servicio]])["result"]
        self.assertEqual(quedan, [nuevo])

    def test_pedido_con_tarea(self):
        usuario = self.usuarios["consulta"]
        usuario.groups_id = [Command.link(self.env.ref("sales_team.group_sale_salesman_all_leads").id)]
        self.tarea.allocated_hours = 1
        pedido = self.pedido_con_tarea
        self.assertTrue(self._permitido(self._llamar(usuario, "sale.order", "write", pedido.ids, {"note": "x"})))
        self.assertEqual(self.tarea.allocated_hours, sum(pedido.order_line.mapped("product_uom_qty")))
        self.assertFalse(self._permitido(
            self._llamar(usuario, "project.task", "write", self.tarea.ids, {"allocated_hours": 9})))
