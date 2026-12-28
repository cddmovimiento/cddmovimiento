from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .common import SECRETO, DatosAcceso


@tagged("post_install", "-at_install")
class TestFuncionesDominio(TransactionCase, DatosAcceso):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def test_sin_permiso_no_devuelven_nada(self):
        casos = {
            "ir.config_parameter": [["key", "=", SECRETO]],
            "ir.mail_server": [["id", ">", 0]],
            "hr.payslip": [["id", ">", 0]],
            "sale.order": [["id", ">", 0]],
        }
        for modelo, dominio in casos.items():
            with self.subTest(modelo), mute_logger("odoo.addons.base.models.ir_model"):
                M = self.env[modelo].with_user(self.interno)
                self.assertFalse(M.check_access_rights("read", raise_exception=False))
                self.assertEqual(M.domain_name_search(""), [])
                with self.assertRaises(AccessError):
                    M.get_widget_count(dominio)

    def test_campo_reservado_no_se_puede_deducir(self):
        """Contar por un campo sin permiso revelaría su valor."""
        E = self.env["hr.employee"].with_user(self.interno)
        for campo in ("rfc", "no_cuenta", "no_empleado"):
            with self.subTest(campo), self.assertRaises(AccessError):
                E.get_widget_count([[campo, "!=", False]])

    def test_respetan_las_reglas_de_empresa(self):
        """Un vendedor de la empresa A no ve ni cuenta pedidos de la B."""
        vendedor = self._usuario("vendedor_ficticio", [self.env.ref("sales_team.group_sale_salesman_all_leads").id])
        S = self.env["sale.order"].with_user(vendedor)
        ids = (self.pedido_con_tarea + self.pedido_otra_empresa).ids
        self.assertEqual(S.get_widget_count([["id", "in", ids]]), 1)
        nombres = [i for i, _nombre in S.domain_name_search("", [["id", "in", ids]])]
        self.assertEqual(nombres, self.pedido_con_tarea.ids)

    def test_con_permiso_dan_lo_mismo_que_antes(self):
        """Con acceso completo, coincide con la versión original (sudo)."""
        admin = self._usuario("admin_ficticio", [self.env.ref("base.group_system").id])
        for modelo in ("res.partner", "ir.model", "res.groups", "res.lang"):
            with self.subTest(modelo):
                M = self.env[modelo].with_user(admin)
                self.assertEqual(M.domain_name_search("a", [], "ilike", 8), M.sudo().name_search("a", [], "ilike", 8))
                self.assertEqual(M.get_widget_count([["id", ">", 3]]), M.sudo().search_count([("id", ">", 3)]))

    def test_filtros_de_fecha_siguen_funcionando(self):
        """El operador propio 'date_filter' de Access Studio se sigue traduciendo."""
        P = self.env["res.partner"].with_user(self.interno)
        self.assertGreaterEqual(P.get_widget_count([["create_date", "date_filter", "today"]]), 1)
        self.assertEqual(P.get_widget_count([["create_date", "date_filter", "next_year"]]), 0)

    def test_filtro_vacio(self):
        P = self.env["res.partner"].with_user(self.interno)
        self.assertEqual(P.get_widget_count([]), P.search_count([]))
