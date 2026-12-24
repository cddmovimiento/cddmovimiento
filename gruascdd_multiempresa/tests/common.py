import sys
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command
from odoo.addons.gruascdd_acceso_apps.tests.common import DatosAcceso

PERFILES = ("consulta", "operador", "supervisor", "administrador")
OPCIONES = (
    "gruas_mostrar_ubicacion", "gruas_ocultar_modelo", "gruas_ocultar_empleados",
    "gruas_bitacora_nueva", "gruas_solo_admin_elimina", "gruas_exigir_perfil",
)


class DatosMultiempresa(DatosAcceso):
    """Datos ficticios de gruascdd_acceso_apps más una unidad y un ayudante por empresa."""

    @classmethod
    def preparar_datos(cls):
        super().preparar_datos()
        cls.empresas = cls.empresa_a + cls.empresa_b
        cls.unidad_a = cls.unidad
        cls.unidad_b = cls.unidad.copy({"license_plate": "FIC-B", "company_id": cls.empresa_b.id})
        cls.unidad_sin = cls.unidad.copy({"license_plate": "FIC-0"})
        cls.unidad_sin.company_id = False
        cls.tarea_b = cls.env["project.task"].search([("project_id", "=", cls.proyecto_b.id)], limit=1)

    def _simular_peticion(self, usuario=None):
        """Access Studio lee la petición web al armar vistas y permisos; en estas pruebas no hay una."""
        env = self.env(user=usuario) if usuario else self.env
        peticion = SimpleNamespace(env=env, registry=env.registry, httprequest=SimpleNamespace(cookies={}))
        for nombre, modulo in list(sys.modules.items()):
            if nombre.startswith((
                "odoo.addons.simplify_access_management.models.", "odoo.addons.advanced_web_domain_widget.models.",
            )) and hasattr(modulo, "request"):
                self.startPatcher(patch.object(modulo, "request", peticion))

    @classmethod
    def _bitacora(cls, tarea, unidad, usuario=None, **valores):
        return cls.env["project.binnacle"].with_user(usuario or cls.env.user).create(
            cls._valores_bitacora(tarea, unidad, **valores))

    @classmethod
    def _valores_bitacora(cls, tarea, unidad, **valores):
        return {
            "parent_id": tarea.id,
            "parent_id_int": tarea.id,
            "product_id": cls.producto.id,
            "vehicle_id": unidad.id,
            "date_init": datetime(2026, 12, 1, 14),
            "date_end": datetime(2026, 12, 1, 20),
            "folio": "F-1",
            "odometer_init": 10, "odometer_end": 20,
            "hourmeter_init": 100, "hourmeter_end": 106,
            "gasolina": 35.5,
            # Los tres: el reporte diario de gruascdd_report falla si falta alguno.
            "gruero_id": cls.empleado.id, "ayudante_id": cls.empleado.id, "tercer_ayudante_id": cls.empleado.id,
            **valores,
        }

    @classmethod
    def _dar_empresas(cls, usuario, empresas):
        usuario.write({"company_id": empresas[0].id, "company_ids": [Command.set(empresas.ids)]})
