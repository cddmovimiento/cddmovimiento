from odoo import models


class ProjectTaskXlsx(models.AbstractModel):
    _inherit = "report.project.task.xlsx"

    def generate_xlsx_report(self, workbook, data, obj):
        # Una persona de una sola empresa no puede abrir la unidad ni los
        # empleados de la otra, y un servicio cruzado detenía todo el Excel. Se
        # leen por adelantado, solo los de bitácoras que ya puede ver.
        lineas = self.env["sale.order"].search([]).tasks_ids.binnacle_ids.sudo()
        unidades = lineas.vehicle_id
        if "x_studio_numero_economico" in unidades._fields:
            unidades.mapped("x_studio_numero_economico")
        (lineas.gruero_id | lineas.ayudante_id | lineas.tercer_ayudante_id).mapped("name")
        return super().generate_xlsx_report(workbook, data, obj)
