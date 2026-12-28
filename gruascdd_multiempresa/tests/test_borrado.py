from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .test_perfiles import DatosPerfiles

LIMITADOS = ("tarea", "bitacora", "diesel", "horometro", "odometro")


@tagged("post_install", "-at_install")
class TestBorrado(TransactionCase, DatosPerfiles):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def _elimina(self, registro, usuario):
        return self._puede(lambda: registro.with_user(usuario).unlink())

    def _archiva(self, registro, usuario):
        return self._puede(lambda: registro.with_user(usuario).action_archive())

    def test_con_perfil_solo_administrador(self):
        for nombre, (registro, _n, _c) in self._casos().items():
            for perfil, usuario in self.usuarios.items():
                with self.subTest(nombre, perfil=perfil):
                    # Las líneas de un servicio las administran también Operador y Supervisor.
                    espera = perfil != "consulta" if nombre == "falla" else perfil == "administrador"
                    self.assertEqual(self._elimina(registro, usuario), espera)

    def test_ser_administrador_de_odoo_no_basta(self):
        operador = self.usuarios["operador"]
        operador.groups_id = [Command.link(self.env.ref(g).id) for g in (
            "fleet.fleet_group_manager", "project.group_project_manager", "industry_fsm.group_fsm_manager")]
        for nombre, (registro, _n, _c) in self._casos().items():
            if nombre != "falla":
                with self.subTest(nombre):
                    self.assertFalse(self._elimina(registro, operador))
        self.assertFalse(self._elimina(self.unidad_sin, operador))

    def test_sin_perfil_segun_la_opcion(self):
        for opcion in ("gruas_solo_admin_elimina", "gruas_exigir_perfil"):
            de_a, de_b = self._casos(), self._casos(self.tarea_b, self.unidad_b)
            self.empresa_b[opcion] = True
            for nombre in LIMITADOS:
                with self.subTest(nombre, opcion=opcion):
                    contexto = {"allowed_company_ids": self.empresas.ids}
                    self.assertTrue(self._elimina(de_a[nombre][0].with_context(**contexto), self.sin_perfil))
                    self.assertFalse(self._elimina(de_b[nombre][0].with_context(**contexto), self.sin_perfil))
            self.empresa_b[opcion] = False

    def test_solo_admin_elimina_no_impide_editar(self):
        self.empresa_a.gruas_solo_admin_elimina = True
        for nombre, (registro, nuevos, cambios) in self._casos().items():
            with self.subTest(nombre):
                self.assertTrue(self._crea(registro, nuevos, self.sin_perfil))
                self.assertTrue(self._edita(registro, cambios, self.sin_perfil))

    def test_quitar_la_linea_desde_la_tarea(self):
        linea = self._bitacora(self.tarea, self.unidad_a)
        quitar = {"binnacle_ids": [Command.delete(linea.id)]}
        for perfil, usuario in self.usuarios.items():
            with self.subTest(perfil):
                self.assertEqual(self._edita(self.tarea, quitar, usuario), perfil == "administrador")
        self.empresa_a.gruas_solo_admin_elimina = True
        self.assertFalse(self._edita(self.tarea, quitar, self.sin_perfil))

    def test_rechazar_no_borra_las_lecturas(self):
        linea = self._bitacora(self.tarea, self.unidad_a)
        diesel = self.env["fleet.vehicle.gas"].browse(linea.gas_id)
        with self.assertRaises(AccessError):
            linea.with_user(self.usuarios["operador"]).unlink()
        self.assertTrue(diesel.exists())

    def test_borrado_autorizado_elimina_las_lecturas(self):
        linea = self._bitacora(self.tarea, self.unidad_a)
        lecturas = [self.env[m].browse(linea[c]) for m, c in (
            ("fleet.vehicle.gas", "gas_id"), ("fleet.vehicle.hourmeter", "hourmeter_id"),
            ("fleet.vehicle.odometer", "odometer_id"))]
        lecturas[0].active = False  # también la archivada
        linea.with_user(self.usuarios["administrador"]).unlink()
        self.assertFalse(any(lectura.exists() for lectura in lecturas))

    def test_procesos_internos(self):
        self.empresa_a.write({"gruas_solo_admin_elimina": True, "gruas_exigir_perfil": True})
        for nombre, (registro, _n, _c) in self._casos().items():
            with self.subTest(nombre):
                registro.with_user(self.usuarios["consulta"]).sudo().unlink()

    def test_pendientes_personales(self):
        self.empresa_a.gruas_solo_admin_elimina = True
        for usuario in (self.usuarios["operador"], self.sin_perfil):
            with self.subTest(usuario.login):
                propio = self.env["project.task"].with_user(usuario).create({
                    "name": "Personal", "project_id": False, "user_ids": [Command.set(usuario.ids)]})
                self.assertTrue(self._elimina(propio, usuario))
                # Quitarle el proyecto a una tarea de trabajo no la vuelve personal.
                ajena = self.env["project.task"].create({
                    "name": "De trabajo", "project_id": self.proyecto.id, "user_ids": [Command.set(usuario.ids)]})
                self._bitacora(ajena, self.unidad_a)
                ajena.with_user(usuario).write({"project_id": False})
                self.assertFalse(self._elimina(ajena, usuario))

    def test_borrar_el_proyecto_no_evade_el_limite(self):
        operador = self.usuarios["operador"]
        operador.groups_id = [Command.link(self.env.ref("project.group_project_manager").id)]
        proyecto = self.env["project.project"].create({"name": "Con tarea", "company_id": self.empresa_a.id})
        vacio = proyecto.copy({"name": "Vacío"})
        self.env["project.task"].with_user(operador).create({"name": "Propia", "project_id": proyecto.id})
        self.assertFalse(self._elimina(proyecto, operador))
        self.assertTrue(self._elimina(vacio, operador))
        # Odoo solo deja borrar el proyecto si las tareas también son de quien lo borra.
        administrador = self.usuarios["administrador"]
        proyecto.tasks.user_ids = [Command.link(administrador.id)]
        self.assertTrue(self._elimina(proyecto, administrador))

    # Archivado

    def test_quien_archiva(self):
        casos = self._casos()
        for nombre in ("tarea", "diesel", "horometro"):
            for perfil, usuario in {**self.usuarios, "sin perfil": self.sin_perfil}.items():
                with self.subTest(nombre, perfil=perfil):
                    espera = perfil in ("supervisor", "administrador") or (perfil == "sin perfil" and nombre == "tarea")
                    self.assertEqual(self._archiva(casos[nombre][0], usuario), espera)
                    if nombre != "tarea":
                        nuevo = {**casos[nombre][1], "active": False}
                        self.assertEqual(self._crea(casos[nombre][0], nuevo, usuario), espera)

    def test_recuperar_tambien_exige_supervisor(self):
        diesel = self.env["fleet.vehicle.gas"].create({"vehicle_id": self.unidad_a.id, "value": 1, "active": False})
        self.assertFalse(self._edita(diesel, {"active": True}, self.usuarios["operador"]))
        self.assertTrue(self._edita(diesel, {"active": False, "value": 2}, self.usuarios["operador"]))
        self.assertTrue(self._edita(diesel, {"active": True}, self.usuarios["supervisor"]))

    def test_archivado_no_cuenta_como_ultima_lectura(self):
        for modelo, campo in (("fleet.vehicle.hourmeter", "hourmeter"), ("fleet.vehicle.gas", "gas")):
            crear = lambda fecha, valor: self.env[modelo].create(  # noqa: E731, B023
                {"vehicle_id": self.unidad_sin.id, "date": fecha, "value": valor})
            crear("2026-12-01", 10)
            ultima = crear("2026-12-02", 999)
            self.assertEqual(self.unidad_sin[campo], 999)
            ultima.with_user(self.usuarios["supervisor"]).action_archive()
            self.env.invalidate_all()
            self.assertEqual(self.unidad_sin[campo], 10)

    # Adjuntos: quedan fuera del límite

    def test_adjuntos_de_un_servicio(self):
        self.empresa_a.gruas_solo_admin_elimina = True
        servicio = self._casos()["servicio"][0]
        Adjunto = self.env["ir.attachment"]
        valores = {"name": "reporte.pdf", "raw": b"%PDF-1", "res_model": servicio._name, "res_id": servicio.id}
        anterior = Adjunto.create(valores)
        self.assertFalse(self._elimina(anterior, self.usuarios["consulta"]))
        nuevo = Adjunto.with_user(self.usuarios["operador"]).create(valores)
        anterior.with_user(self.usuarios["operador"]).unlink()
        self.assertEqual(Adjunto.search([("res_model", "=", servicio._name), ("res_id", "=", servicio.id)]), nuevo)
