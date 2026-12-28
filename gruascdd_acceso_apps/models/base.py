from odoo import api, models
from odoo.addons.advanced_web_domain_widget.models.domain_prepare import prepare_domain_v2
from odoo.exceptions import AccessError


class Base(models.AbstractModel):
    _inherit = "base"

    # advanced_web_domain_widget ejecuta estas dos funciones con sudo(), así que
    # cualquier usuario podía consultar cualquier modelo. Aquí se repiten sin
    # sudo(); no se llama a super() porque volvería a saltarse los permisos.

    @api.model
    def domain_name_search(self, name="", args=None, operator="ilike", limit=100):
        try:
            return self.name_search(name, args, operator, limit)
        except AccessError:
            # Sin permiso no hay opciones: el buscador de Access Studio queda
            # vacío en lugar de mostrar un error por cada tecla.
            return []

    @api.model
    def get_widget_count(self, args):
        # Sin permiso se rechaza y la pantalla lo muestra como filtro inválido.
        # Un cero se confundiría con un filtro sin resultados.
        domain = []
        for leaf in args:
            if isinstance(leaf, (tuple, list)):
                domain += prepare_domain_v2(leaf)
        return self.search_count(domain)
