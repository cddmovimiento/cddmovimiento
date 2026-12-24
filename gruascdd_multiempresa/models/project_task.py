from odoo import api, fields, models

from .sale_order import HORAS_DEL_PEDIDO


class ProjectTask(models.Model):
    _name = "project.task"
    _inherit = ["gruascdd.perfil.mixin", "project.task"]

    gruas_mostrar_ubicacion = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)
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
            tarea.gruas_mostrar_ubicacion = empresa.gruas_mostrar_ubicacion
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
