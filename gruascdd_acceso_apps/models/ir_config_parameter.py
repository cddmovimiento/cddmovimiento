from odoo import _, api, models
from odoo.exceptions import AccessError

PARAMETROS_PERMITIDOS = frozenset({
    "cdd_app.servicio_externo.min_version",
    "cdd_app.servicio_externo.store_url",
    "cdd_app.flota.min_version",
    "cdd_app.flota.store_url",
})


class IrConfigParameter(models.Model):
    _inherit = "ir.config_parameter"

    def _es_cuenta_de_app(self):
        """Cuenta del grupo que actúa con sus propios permisos.

        Los procesos internos de Odoo leen parámetros con sudo() y no se limitan.
        """
        return not self.env.su and self.env.user.has_group("gruascdd_acceso_apps.group_acceso_apps")

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        # El límite va aquí y no en una regla ni en ir.model.access, porque
        # simplify_access_management puede reemplazar ambas. get_param y todas
        # las lecturas y escrituras del modelo pasan por este método.
        if self._es_cuenta_de_app():
            if raise_exception:
                raise AccessError(_("Esta cuenta no puede consultar ni cambiar parámetros del sistema."))
            return False
        return super().check_access_rights(operation, raise_exception)

    @api.model
    def _parametro_solicitado(self, domain, field_names):
        """Devuelve la clave si la consulta es exactamente la que hacen las apps."""
        if list(field_names or []) != ["value"] or not isinstance(domain, (list, tuple)) or len(domain) != 1:
            return None
        leaf = domain[0]
        if not isinstance(leaf, (list, tuple)) or len(leaf) != 3:
            return None
        campo, operador, clave = leaf
        if campo == "key" and operador == "=" and isinstance(clave, str) and clave in PARAMETROS_PERMITIDOS:
            return clave
        return None

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None, **read_kwargs):
        if self._es_cuenta_de_app():
            clave = self._parametro_solicitado(domain, fields)
            if clave:
                parametro = self.sudo().search([("key", "=", clave)], limit=1)
                return [{"id": p.id, "value": p.value} for p in parametro]
        return super().search_read(domain, fields, offset, limit, order, **read_kwargs)
