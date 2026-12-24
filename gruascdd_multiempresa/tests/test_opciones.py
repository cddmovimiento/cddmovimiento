from lxml import etree

from odoo.tests import Form, TransactionCase, tagged

from .common import OPCIONES, DatosMultiempresa


@tagged("post_install", "-at_install")
class TestOpciones(TransactionCase, DatosMultiempresa):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_datos()

    def setUp(self):
        super().setUp()
        self._simular_peticion()

    def _campos_visibles(self, tarea, **contexto):
        """Etiquetas que muestra el formulario, evaluando "invisible" con los datos de la tarea."""
        tarea = tarea.with_context(**contexto)
        arch = etree.fromstring(tarea.get_view(self.env.ref("project.view_task_form2").id, "form")["arch"])
        visibles = []
        for nodo in arch.iter("field"):
            nombre = nodo.get("name")
            if nombre not in ("pozo", "model_fleet_id", "employee_ids") or nodo.xpath("ancestor::field"):
                continue
            regla = nodo.get("invisible") or "False"
            if not eval(regla, {o: tarea[o] for o in OPCIONES[:3]}):  # noqa: S307 (vista propia)
                visibles.append(nodo.get("string") or tarea._fields[nombre].string)
        return sorted(visibles)

    def test_nacen_apagadas(self):
        nueva = self.env["res.company"].create({"name": "Empresa ficticia nueva"})
        for empresa in nueva + self.empresas:
            self.assertFalse(any(empresa[o] for o in OPCIONES))

    def test_cada_opcion_cambia_solo_su_empresa(self):
        for opcion in OPCIONES:
            with self.subTest(opcion):
                with Form(self.env["res.config.settings"].with_company(self.empresa_b)) as ajustes:
                    ajustes[opcion] = True
                ajustes.save().execute()
                self.assertTrue(self.empresa_b[opcion])
                self.assertFalse(self.empresa_a[opcion])

    def test_apagadas_la_tarea_se_ve_igual(self):
        esperado = ["Empleados", "Modelo de la grúa", "Pozo"]
        self.assertEqual(self._campos_visibles(self.tarea), esperado)
        self.assertEqual(self._campos_visibles(self.tarea_b), esperado)

    def test_manda_la_empresa_de_la_tarea(self):
        self.empresa_b.write({"gruas_mostrar_ubicacion": True, "gruas_ocultar_modelo": True})
        for activas in (self.empresas, self.empresa_a, self.empresa_b):
            contexto = {"allowed_company_ids": activas.ids}
            self.assertEqual(self._campos_visibles(self.tarea_b, **contexto), ["Empleados", "Ubicación"])
            self.assertEqual(
                self._campos_visibles(self.tarea, **contexto), ["Empleados", "Modelo de la grúa", "Pozo"])

    def test_empleados_tiene_su_propia_casilla(self):
        self.empresa_b.gruas_ocultar_empleados = True
        self.assertEqual(self._campos_visibles(self.tarea_b), ["Modelo de la grúa", "Pozo"])

    def test_tarea_sin_empresa(self):
        self.empresa_b.gruas_mostrar_ubicacion = True
        proyecto = self.env["project.project"].create({"name": "Sin empresa", "company_id": False})
        tarea = self.env["project.task"].create({"name": "Sin empresa", "project_id": proyecto.id})
        self.assertFalse(tarea.company_id)
        self.assertTrue(tarea.with_company(self.empresa_b).gruas_mostrar_ubicacion)
        self.assertFalse(tarea.with_company(self.empresa_a).gruas_mostrar_ubicacion)
        # Con pedido, manda el pedido aunque la empresa activa sea otra.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE project_task SET sale_order_id = %s WHERE id = %s", [self.pedido_otra_empresa.id, tarea.id])
        self.env.invalidate_all()
        self.assertTrue(tarea.with_company(self.empresa_a).gruas_mostrar_ubicacion)

    def test_el_mismo_dato_con_las_dos_etiquetas(self):
        self.empresa_b.gruas_mostrar_ubicacion = True
        with Form(self.tarea_b) as formulario:
            formulario.pozo = "Patio 4"
        self.assertEqual(self.tarea_b.pozo, "Patio 4")
