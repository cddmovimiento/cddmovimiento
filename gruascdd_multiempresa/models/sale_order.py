from odoo import models

# Se guarda en la transacción del servidor y no en el contexto, que lo puede
# enviar cualquiera por conexión externa.
HORAS_DEL_PEDIDO = "gruascdd_multiempresa.horas_del_pedido"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def write(self, vals):
        if self.env.su:
            return super().write(vals)
        # Al guardar un pedido, gruascdd_report actualiza las horas de su tarea
        # con los permisos de quien guarda. Mientras dura, project.task permite
        # solo ese cambio aunque el perfil no deje editar tareas.
        pedido = self.sudo()
        en_curso = self.env.cr.cache.setdefault(HORAS_DEL_PEDIDO, set())
        nuevas = set((pedido.tasks_ids | pedido.order_line.task_id).ids) - en_curso
        en_curso |= nuevas
        try:
            return super().write(vals)
        finally:
            en_curso -= nuevas
