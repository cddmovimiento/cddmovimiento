from odoo.exceptions import AccessError
from odoo.tests import Form, TransactionCase, tagged
from odoo.tools import mute_logger

from .common import DatosMultiempresa

REGLAS = ("diesel", "horometro", "bitacora", "servicio_bitacora", "servicio_verificacion", "servicio_fallas",
          "notificaciones")


@tagged("post_install", "-at_install")
class TestSeparacion(TransactionCase, DatosMultiempresa):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()
        grupos = (cls.env.ref("base.group_user") + cls.env.ref("project.group_project_user") + cls.env.ref(
            "fleet.fleet_group_manager") + cls.env.ref("base.group_allow_export")).ids
        cls.solo_a = cls._usuario("solo_a_ficticio", grupos)
        cls.solo_b = cls._usuario("solo_b_ficticio", grupos)
        cls._dar_empresas(cls.solo_b, cls.empresa_b)
        cls.ambas = cls._usuario("ambas_ficticio", grupos)
        cls._dar_empresas(cls.ambas, cls.empresas)
        cls.registros = {}
        for empresa, tarea, unidad in (
            (cls.empresa_a, cls.tarea, cls.unidad_a), (cls.empresa_b, cls.tarea_b, cls.unidad_b),
        ):
            linea = cls._bitacora(tarea, unidad)
            servicio = cls.env["fleet.vehicle.log.services"].create({
                "vehicle_id": unidad.id, "service_type_id": cls.tipo_falla.id, "ubicacion": "Patio",
                "binnacle_ids": [(0, 0, {"type_activity": "servicio"})],
                "verification_list_ids": [(0, 0, {"nombre": "Aceite"})],
                "failure_ids": [(0, 0, {"description": "Fuga"})],
            })
            cls.registros[empresa] = [
                linea, cls.env["fleet.vehicle.gas"].browse(linea.gas_id),
                cls.env["fleet.vehicle.hourmeter"].browse(linea.hourmeter_id),
                servicio, servicio.binnacle_ids, servicio.verification_list_ids, servicio.failure_ids,
                cls.env["fleet.maintenance.notifications"].create({"name": "Aviso", "vehicle_id": unidad.id}),
            ]

    @classmethod
    def _reglas(cls):
        return cls.env["ir.rule"].union(*(
            cls.env.ref("gruascdd_multiempresa.regla_empresa_" + regla) for regla in REGLAS))

    def _ve(self, usuario, registro, empresas=None):
        modelo = registro.browse().with_user(usuario)
        if empresas:
            modelo = modelo.with_context(allowed_company_ids=empresas.ids)
        dominio = [("id", "=", registro.id)]
        encontrado = bool(modelo.search(dominio))
        self.assertEqual(bool(modelo.search_count(dominio)), encontrado)
        self.assertEqual(bool(modelo.read_group(dominio, ["id"], [])[0]["__count"]), encontrado)
        return encontrado

    def test_nacen_apagadas(self):
        self.assertEqual(len(self._reglas()), len(REGLAS))
        self.assertFalse(any(self._reglas().mapped("active")))
        for registro in self.registros[self.empresa_b]:
            if registro._name != "fleet.vehicle.log.services":
                self.assertTrue(self._ve(self.solo_a, registro), registro._name)

    def test_cada_empresa_ve_solo_lo_suyo(self):
        self._reglas().active = True
        for usuario, propia, ajena in (
            (self.solo_a, self.empresa_a, self.empresa_b), (self.solo_b, self.empresa_b, self.empresa_a),
        ):
            for suyo, otro in zip(self.registros[propia], self.registros[ajena]):
                with self.subTest(suyo._name, usuario=usuario.login):
                    self.assertTrue(self._ve(usuario, suyo))
                    self.assertFalse(self._ve(usuario, otro))
                    suyo.with_user(usuario).export_data(["id"])
                    self.env.invalidate_all()
                    with mute_logger("odoo.addons.base.models.ir_rule"), self.assertRaises(AccessError):
                        otro.with_user(usuario).read(["display_name"])
                    with mute_logger("odoo.addons.base.models.ir_rule"), self.assertRaises(AccessError):
                        otro.with_user(usuario).export_data(["vehicle_id" if "vehicle_id" in otro else "parent_id"])

    def test_usuario_de_ambas_empresas(self):
        self._reglas().active = True
        for de_a, de_b in zip(self.registros[self.empresa_a], self.registros[self.empresa_b]):
            with self.subTest(de_a._name):
                self.assertTrue(self._ve(self.ambas, de_a, self.empresas) and self._ve(self.ambas, de_b, self.empresas))
                self.assertTrue(self._ve(self.ambas, de_b, self.empresa_b))
                self.assertFalse(self._ve(self.ambas, de_a, self.empresa_b))

    def test_sin_empresa_no_se_muestra_a_nadie(self):
        self._reglas().active = True
        diesel = self.registros[self.empresa_a][1]
        self.env.flush_all()
        self.env.cr.execute("UPDATE fleet_vehicle_gas SET company_id = NULL WHERE id = %s", [diesel.id])
        self.env.invalidate_all()
        self.assertFalse(self._ve(self.ambas, diesel, self.empresas))

    def test_captura_con_las_reglas_encendidas(self):
        self._reglas().active = True
        linea = self._bitacora(self.tarea, self.unidad_a, self.solo_a)
        self.assertTrue(self._ve(self.solo_a, linea))
        self.unidad_a.with_user(self.solo_a).write({"gas": 40, "hourmeter": 900})
        self.assertEqual(self.unidad_a.with_user(self.solo_a).gas, 40)

    def test_filtro_de_access_studio_sustituye_la_regla(self):
        """Comportamiento conocido (propuesta 2.5): por eso F1 debe quedar sin filas antes de activar."""
        if "access.management" not in self.env:
            self.skipTest("simplify_access_management no está instalado")
        self._simular_peticion()
        self._reglas().active = True
        de_b = self.registros[self.empresa_b][1]
        for dominios in (["[]"], ['[["value", ">", 0]]'], ["[]", '[["value", ">", 0]]']):
            with self.subTest(dominios):
                filtros = [self._filtro_access_studio(self.solo_a, "fleet.vehicle.gas", d) for d in dominios]
                self.assertTrue(self._ve(self.solo_a, de_b), "El filtro muestra la otra empresa")
                for filtro in filtros:
                    filtro.active = False
                self.env.flush_all()
                self.env.registry.clear_cache()
                self.assertFalse(self._ve(self.solo_a, de_b), "Sin el filtro, la regla vuelve a aplicar")

    # Servicios de flota

    def _servicio(self, usuario, unidad, **valores):
        return self.env["fleet.vehicle.log.services"].with_user(usuario).create({
            "vehicle_id": unidad.id, "service_type_id": self.tipo_falla.id, "ubicacion": "Patio", **valores})

    def test_servicio_toma_la_empresa_de_la_unidad(self):
        self.assertEqual(self._servicio(self.ambas, self.unidad_b).company_id, self.empresa_b)
        self.assertEqual(self._servicio(self.ambas, self.unidad_b, company_id=False).company_id, self.empresa_b)
        self.assertEqual(self._servicio(self.ambas, self.unidad_sin).company_id, self.empresa_a)
        # Si se indica, se respeta.
        self.assertEqual(
            self._servicio(self.ambas, self.unidad_b, company_id=self.empresa_a.id).company_id, self.empresa_a)

    def test_servicio_en_pantalla(self):
        self._simular_peticion(self.ambas)
        with Form(self.env["fleet.vehicle.log.services"].with_user(self.ambas)) as formulario:
            formulario.vehicle_id = self.unidad_b
            formulario.ubicacion = "Patio"
            formulario.service_type_id = self.tipo_falla
        self.assertEqual(formulario.record.company_id, self.empresa_b)
