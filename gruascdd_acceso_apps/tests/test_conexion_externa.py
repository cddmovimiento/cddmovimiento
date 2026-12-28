import json

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import PERMITIDOS, SECRETO, DatosAcceso


@tagged("post_install", "-at_install")
class TestConexionExterna(HttpCase, DatosAcceso):
    """Las mismas llamadas de las apps: JSON-RPC, número de usuario y llave de API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()
        cls.llave = cls.env["res.users.apikeys"].with_user(cls.app)._generate(None, "app ficticia")
        cls.llave_interno = cls.env["res.users.apikeys"].with_user(cls.interno)._generate(None, "ficticia")

    def _llamar(self, modelo, metodo, *args, usuario=None, kwargs=None):
        usuario = usuario or self.app
        llave = self.llave if usuario == self.app else self.llave_interno
        parametros = [self.env.cr.dbname, usuario.id, llave, modelo, metodo, *args]
        funcion = "execute"
        if kwargs is not None:
            funcion = "execute_kw"
            parametros = [self.env.cr.dbname, usuario.id, llave, modelo, metodo, list(args), kwargs]
        with mute_logger("odoo.http", "odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule"):
            respuesta = self.url_open("/jsonrpc", headers={"Content-Type": "application/json"}, data=json.dumps({
                "jsonrpc": "2.0", "method": "call", "id": 1,
                "params": {"service": "object", "method": funcion, "args": parametros},
            }))
        return respuesta.json()

    def _rechazado(self, respuesta):
        self.assertNotIn("result", respuesta)
        self.assertEqual(respuesta["error"]["data"]["name"], "odoo.exceptions.AccessError")

    def test_parametros(self):
        for clave, valor in PERMITIDOS.items():
            r = self._llamar("ir.config_parameter", "search_read", [["key", "=", clave]], ["value"])
            self.assertEqual(r["result"][0]["value"], valor)
            r = self._llamar("ir.config_parameter", "search_read",
                             kwargs={"domain": [["key", "=", clave]], "fields": ["value"]})
            self.assertEqual(r["result"][0]["value"], valor)
        self._rechazado(self._llamar("ir.config_parameter", "search_read", [["key", "=", SECRETO]], ["value"]))
        self._rechazado(self._llamar("ir.config_parameter", "get_param", SECRETO))
        self._rechazado(self._llamar("ir.config_parameter", "get_widget_count", [["key", "=", SECRETO]]))
        self.assertEqual(self._llamar("ir.config_parameter", "domain_name_search", SECRETO)["result"], [])

    def test_dos_funciones_para_cualquier_usuario(self):
        r = self._llamar("ir.config_parameter", "domain_name_search", "", usuario=self.interno)
        self.assertEqual(r["result"], [])
        self._rechazado(self._llamar(
            "ir.config_parameter", "get_widget_count", [["key", "=", SECRETO]], usuario=self.interno))

    def test_flujo_y_rechazos(self):
        r = self._llamar("hr.employee", "search_read", [["no_empleado", "=", "F-001"]], ["no_empleado", "type_employee"])
        self.assertEqual(r["result"][0]["type_employee"], "gruero")
        self._rechazado(self._llamar("hr.employee", "search_read", [], ["no_cuenta"]))
        self._rechazado(self._llamar("res.users", "write", [self.interno.id], {"name": "x"}))
        r = self._llamar("fleet.vehicle.log.services", "create", {
            "vehicle_id": self.unidad.id, "service_type_id": self.tipo_falla.id, "ubicacion": "Patio", "odometer": 7})
        self.assertIsInstance(r["result"], int)
        self._rechazado(self._llamar("fleet.vehicle.log.services", "unlink", [r["result"]]))
