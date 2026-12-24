from odoo import models

SIN_PERFIL, CONSULTA, OPERADOR, SUPERVISOR, ADMINISTRADOR = range(5)
PERFILES = (
    (ADMINISTRADOR, "gruascdd_multiempresa.perfil_administrador"),
    (SUPERVISOR, "gruascdd_multiempresa.perfil_supervisor"),
    (OPERADOR, "gruascdd_multiempresa.perfil_operador"),
    (CONSULTA, "gruascdd_multiempresa.perfil_consulta"),
)


class ResUsers(models.Model):
    _inherit = "res.users"

    def _gruas_perfil(self):
        """Perfil del usuario. Si llegara a tener dos, vale el más alto."""
        for perfil, grupo in PERFILES:
            if self.has_group(grupo):
                return perfil
        return SIN_PERFIL
