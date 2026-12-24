from odoo import models

from .res_users import SIN_PERFIL


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _fetch_field(self, field):
        # Al abrir una tarea con empleados, Odoo carga por adelantado toda la ficha,
        # incluidos los datos de nómina que nomina_cfdi no reserva a Recursos Humanos,
        # y rechaza la consulta. gruascdd_acceso_apps lo resuelve para las apps; aquí,
        # para quien tiene perfil. Los datos privados se siguen rechazando en fetch().
        if (
            not self.env.su
            and self.env.user._gruas_perfil() != SIN_PERFIL
            and not self.check_access_rights("read", raise_exception=False)
        ):
            self = self.with_context(prefetch_fields=False)
        return super(HrEmployee, self)._fetch_field(field)
