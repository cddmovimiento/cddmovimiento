from odoo import models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _fetch_field(self, field):
        # Las apps piden "Empleados" en las tareas. Al leerlo, Odoo intenta cargar
        # por adelantado los demás campos del empleado, incluidos los de nómina,
        # que nomina_cfdi no reserva a Recursos Humanos, y rechaza toda la
        # consulta. Para el grupo se carga solo el campo pedido; los privados se
        # siguen rechazando en fetch().
        if (
            not self.env.su
            and self.env.user.has_group("gruascdd_acceso_apps.group_acceso_apps")
            and not self.check_access_rights("read", raise_exception=False)
        ):
            self = self.with_context(prefetch_fields=False)
        return super(HrEmployee, self)._fetch_field(field)
