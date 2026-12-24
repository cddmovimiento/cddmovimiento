from odoo import api, fields, models

from .sale_order import HORAS_DEL_PEDIDO


class ProjectTask(models.Model):
    _name = "project.task"
    _inherit = ["gruascdd.perfil.mixin", "project.task"]
    _perfil_opcion_borrado = True

    # Solo cambia el texto en pantalla, para todas las empresas. El nombre interno no se
    # toca: lo usan los pedidos, los reportes y quizá Studio.
    pozo = fields.Char(string="Ubicación")

    gruas_ocultar_modelo = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)
    gruas_ocultar_empleados = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)

    def _gruas_empresa(self):
        """Empresa de la tarea: la suya, la del proyecto o la del pedido. Vacía si no hay ninguna."""
        tarea = self.sudo()
        return tarea.company_id or tarea.project_id.company_id or tarea.sale_order_id.company_id

    @api.depends("company_id", "project_id.company_id", "sale_order_id.company_id")
    @api.depends_context("company")
    def _compute_gruas_opciones(self):
        # Manda la empresa de cada tarea y no la activa: con varias empresas
        # activas, cada tarea se ve como corresponde a la suya.
        for tarea in self:
            empresa = tarea._gruas_empresa() or self.env.company
            tarea.gruas_ocultar_modelo = empresa.gruas_ocultar_modelo
            tarea.gruas_ocultar_empleados = empresa.gruas_ocultar_empleados

    def _perfil_empresa(self):
        return self._gruas_empresa()

    def _perfil_exento(self):
        """Pendientes personales: sin proyecto ni pedido, y de la propia persona."""
        self.ensure_one()
        return (
            not self.project_id and not self.parent_id and not self.sale_order_id and not self.binnacle_ids
            and (self.create_uid == self.env.user or self.env.user in self.user_ids)
        )

    @api.model
    def _perfil_motivo(self, operation):
        motivo = super()._perfil_motivo(operation)
        if motivo and operation == "unlink" and not super()._perfil_motivo("write"):
            # Los pendientes personales sí se pueden eliminar: se revisa tarea por tarea.
            return False
        return motivo

    def _perfil_motivo_registros(self, operation):
        if operation == "unlink" and super()._perfil_motivo("unlink"):
            if any(not tarea._perfil_exento() for tarea in self.sudo()):
                return self._perfil_mensaje_borrado()
        return super()._perfil_motivo_registros(operation)

    def _perfil_impide_editar(self):
        return bool(self._perfil_motivo("write") or self._perfil_motivo_registros("write"))

    def write(self, vals):
        if (
            set(vals) == {"allocated_hours"}
            and set(self.ids) <= self.env.cr.cache.get(HORAS_DEL_PEDIDO, set())
            and self._perfil_impide_editar()
        ):
            # Lo pide el pedido de venta que se está guardando; ver sale_order.py.
            self = self.sudo()
        return super().write(vals)

    # Reporte diario

    def reset_binnacle_ids(self):
        # Al terminar de imprimir se borran las fechas elegidas. Imprimir no es
        # editar: quien solo puede leer la tarea también puede imprimirla.
        if self._perfil_impide_editar():
            self.check_access_rights("read")
            self.check_access_rule("read")
            self = self.sudo()
        return super(ProjectTask, self).reset_binnacle_ids()

    def get_binnacle_ids(self):
        # El reporte muestra la placa y los nombres de la cuadrilla. En un
        # servicio cruzado son de la otra empresa y la persona no podría abrirlos.
        return super().get_binnacle_ids().sudo()


class ProjectProject(models.Model):
    _inherit = "project.project"

    def unlink(self):
        # Odoo elimina primero el proyecto y después sus tareas, que para entonces
        # ya no tienen proyecto y parecerían pendientes personales.
        tareas = self.with_context(active_test=False).tasks
        if tareas:
            tareas.check_access_rights("unlink")
            tareas._perfil_revisar("unlink")
        return super().unlink()
