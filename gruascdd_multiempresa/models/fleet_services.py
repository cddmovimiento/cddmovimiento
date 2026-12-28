from odoo import api, models


class FleetVehicleLogServices(models.Model):
    _inherit = "fleet.vehicle.log.services"

    @api.model_create_multi
    def create(self, vals_list):
        # Sin empresa indicada, Odoo pone la del usuario. Las tareas automáticas
        # crean así los servicios de todas las unidades.
        if not self.env.context.get("default_company_id"):
            nuevos = []
            for vals in vals_list:
                unidad = vals.get("vehicle_id") or self.env.context.get("default_vehicle_id")
                if not vals.get("company_id") and unidad:
                    empresa = self.env["fleet.vehicle"].sudo().browse(unidad).company_id
                    if empresa:
                        vals = {**vals, "company_id": empresa.id}
                nuevos.append(vals)
            vals_list = nuevos
        return super().create(vals_list)

    @api.onchange("vehicle_id")
    def _onchange_vehicle_empresa(self):
        # En pantalla, el formulario ya envía la empresa activa.
        if self.vehicle_id.company_id:
            self.company_id = self.vehicle_id.company_id
