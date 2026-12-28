from types import SimpleNamespace
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .common import PERMITIDOS, SECRETO, DatosAcceso


@tagged("post_install", "-at_install")
class TestParametros(TransactionCase, DatosAcceso):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()
        # Con permiso de exportar, para comprobar el límite y no la falta de ese permiso.
        cls.app.groups_id += cls.env.ref("base.group_allow_export")

    def _simular_peticion(self):
        """Access Studio usa la petición web al guardar y al aplicar sus filtros."""
        peticion = SimpleNamespace(
            env=self.env, registry=self.env.registry, httprequest=SimpleNamespace(cookies={}))
        for ruta in (
            "odoo.addons.simplify_access_management.models.access_management.request",
            "odoo.addons.advanced_web_domain_widget.models.domain_prepare.request",
        ):
            self.startPatcher(patch(ruta, peticion))

    def _consulta_app(self, clave, usuario=None):
        modelo = self.env["ir.config_parameter"].with_user(usuario or self.app)
        return modelo.search_read([["key", "=", clave]], ["value"])

    def _comprobar_limite(self):
        """El límite completo; se repite con filtros de Access Studio."""
        for clave, valor in PERMITIDOS.items():
            respuesta = self._consulta_app(clave)
            self.assertEqual([r["value"] for r in respuesta], [valor])
            self.assertEqual(set(respuesta[0]), {"id", "value"})

        registro = self.env["ir.config_parameter"].sudo().search([("key", "=", SECRETO)])
        permitido = self.env["ir.config_parameter"].sudo().search([("key", "=", next(iter(PERMITIDOS)))])
        P = self.env["ir.config_parameter"].with_user(self.app)
        clave = next(iter(PERMITIDOS))
        intentos = {
            "otra clave": lambda: self._consulta_app(SECRETO),
            "clave interna": lambda: self._consulta_app("database.secret"),
            "sin filtro": lambda: P.search_read([], ["value"]),
            "sin campos": lambda: P.search_read([["key", "=", clave]]),
            "otros campos": lambda: P.search_read([["key", "=", clave]], ["key", "value"]),
            "varias claves": lambda: P.search_read([["key", "in", [clave, SECRETO]]], ["value"]),
            "operador ilike": lambda: P.search_read([["key", "ilike", clave]], ["value"]),
            "condición doble": lambda: P.search_read(["|", ["key", "=", clave], ["key", "=", SECRETO]], ["value"]),
            "lista como clave": lambda: P.search_read([["key", "=", [clave, SECRETO]]], ["value"]),
            "search": lambda: P.search([]),
            "search_count": lambda: P.search_count([("value", "like", "v%")]),
            "read": lambda: P.browse(registro.id).read(["value"]),
            "read permitido": lambda: P.browse(permitido.id).read(["value"]),
            "web_read": lambda: P.browse(registro.id).web_read({"value": {}}),
            "web_search_read": lambda: P.web_search_read([], {"value": {}}),
            "name_search": lambda: P.name_search(""),
            "read_group": lambda: P.read_group([], ["key"], ["key"]),
            "export_data": lambda: P.browse(registro.id).export_data(["value"]),
            "copy": lambda: P.browse(registro.id).copy({"key": "x"}),
            "get_param": lambda: P.get_param(SECRETO),
            "get_param permitido": lambda: P.get_param(clave),
            "get_widget_count": lambda: P.get_widget_count([["key", "=", SECRETO]]),
            "set_param": lambda: P.set_param(clave, "9.9.9"),
            "create": lambda: P.create({"key": "nuevo", "value": "x"}),
            "write": lambda: P.browse(permitido.id).write({"value": "9.9.9"}),
            "unlink": lambda: P.browse(permitido.id).unlink(),
        }
        for nombre, intento in intentos.items():
            with self.subTest(nombre), mute_logger("odoo.addons.base.models.ir_model"):
                self.env.invalidate_all()
                with self.assertRaises(AccessError):
                    intento()
        self.assertEqual(P.domain_name_search(SECRETO), [])

    def test_limite(self):
        self._comprobar_limite()

    def test_limite_con_filtros_de_access_studio(self):
        if "access.management" not in self.env:
            self.skipTest("simplify_access_management no está instalado")
        self._simular_peticion()
        for dominio in ("[]", '[("key", "=", "%s")]' % SECRETO, '[("id", "!=", False)]'):
            with self.subTest(dominio):
                registro = self._filtro_access_studio(self.app, "ir.config_parameter", dominio)
                self._comprobar_limite()
                registro.unlink()

    def test_filtro_si_abre_los_parametros_a_quien_no_es_del_grupo(self):
        """Confirma que la prueba anterior ejercita un filtro que de verdad concede acceso."""
        if "access.management" not in self.env:
            self.skipTest("simplify_access_management no está instalado")
        self._simular_peticion()
        self._filtro_access_studio(self.interno, "ir.config_parameter", "[]")
        self.assertEqual(self._consulta_app(SECRETO, self.interno)[0]["value"], "valor-secreto")

    def test_parametro_permitido_que_no_existe(self):
        clave = next(iter(PERMITIDOS))
        self.env["ir.config_parameter"].sudo().search([("key", "=", clave)]).unlink()
        self.assertEqual(self._consulta_app(clave), [])

    def test_administrador_en_el_grupo_tambien_se_limita(self):
        self.app.groups_id += self.env.ref("base.group_system")
        self._comprobar_limite()

    def test_los_demas_no_cambian(self):
        admin = self._usuario("admin_ficticio", [self.env.ref("base.group_system").id])
        self.assertEqual(self._consulta_app(SECRETO, admin)[0]["value"], "valor-secreto")
        self.assertEqual(self.env["ir.config_parameter"].with_user(admin).get_param(SECRETO), "valor-secreto")
        with self.assertRaises(AccessError):
            self._consulta_app(next(iter(PERMITIDOS)), self.interno)

    def test_procesos_internos_no_se_limitan(self):
        P = self.env["ir.config_parameter"].with_user(self.app).sudo()
        self.assertEqual(P.get_param(SECRETO), "valor-secreto")
        self.assertEqual(len(P.search_read([], ["key"])), P.search_count([]))
