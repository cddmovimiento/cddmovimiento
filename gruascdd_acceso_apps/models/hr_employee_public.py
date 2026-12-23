from odoo import fields, models

GRUPO_ACCESO_APPS = "gruascdd_acceso_apps.group_acceso_apps"


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    # Odoo dirige aquí la lectura de hr.employee de quien no es de Recursos
    # Humanos. Las apps necesitan estos dos campos; nadie más los obtiene.
    no_empleado = fields.Char(string="Número de empleado", readonly=True, groups=GRUPO_ACCESO_APPS)
    type_employee = fields.Selection(
        selection=lambda self: self.env["hr.employee"]._fields["type_employee"].selection,
        string="Empleado Operativo",
        readonly=True,
        groups=GRUPO_ACCESO_APPS,
    )
