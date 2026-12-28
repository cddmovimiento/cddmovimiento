from psycopg2 import IntegrityError

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestBitacoraProducto(TransactionCase):
    """Las apps de Servicio Externo envían product_id como texto."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.producto = env["product.product"].create({"name": "Servicio ficticio", "type": "service"})
        marca = env["fleet.vehicle.model.brand"].create({"name": "Marca ficticia"})
        modelo = env["fleet.vehicle.model"].create({"name": "Modelo ficticio", "brand_id": marca.id})
        cls.unidad = env["fleet.vehicle"].create({"model_id": modelo.id, "license_plate": "FIC-1"})
        proyecto = env["project.project"].create({"name": "Proyecto ficticio"})
        cls.tarea = env["project.task"].create({"name": "Tarea ficticia", "project_id": proyecto.id})

    def _valores(self, product_id, **valores):
        return {
            "parent_id": self.tarea.id,
            "parent_id_int": self.tarea.id,
            "product_id": product_id,
            "vehicle_id": self.unidad.id,
            "date_init": "2026-12-01 14:00:00",
            "date_end": "2026-12-01 20:00:00",
            "folio": "F-1",
            "odometer_init": 10, "odometer_end": 20,
            "hourmeter_init": 100, "hourmeter_end": 106,
            "gasolina": 35.5,
            "origen": "tablet",
            **valores,
        }

    def test_producto_como_texto_o_numero(self):
        for enviado in (str(self.producto.id), self.producto.id):
            with self.subTest(enviado=enviado):
                linea = self.env["project.binnacle"].create(self._valores(enviado))
                linea.invalidate_recordset()
                self.assertEqual(linea.product_id, self.producto)
                self.assertTrue(linea.gas_id and linea.hourmeter_id and linea.odometer_id)

    def test_varias_y_desde_la_tarea(self):
        texto = str(self.producto.id)
        lineas = self.env["project.binnacle"].create([self._valores(texto, folio=f"F-{n}") for n in (1, 2)])
        self.assertEqual([linea.product_id for linea in lineas], [self.producto] * 2)
        self.tarea.write({"binnacle_ids": [Command.create(self._valores(texto, folio="F-3"))]})
        self.assertEqual(self.tarea.binnacle_ids.product_id, self.producto)

    def test_producto_invalido_se_rechaza(self):
        for enviado in ("", "0", "null", "abc", False):
            with self.subTest(enviado=enviado), mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
                self.env["project.binnacle"].create(self._valores(enviado))
