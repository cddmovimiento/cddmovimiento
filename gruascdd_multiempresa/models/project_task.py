from odoo import api, fields, models


class ProjectTask(models.Model):
    _inherit = "project.task"

    gruas_mostrar_ubicacion = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)
    gruas_ocultar_modelo = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)
    gruas_ocultar_empleados = fields.Boolean(compute="_compute_gruas_opciones", compute_sudo=True)

    def _gruas_empresa(self):
        """Empresa de la tarea: la suya, la del proyecto o la del pedido. Vacía si no hay ninguna."""
        self.ensure_one()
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
