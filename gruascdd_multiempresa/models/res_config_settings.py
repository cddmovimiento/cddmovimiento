from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    gruas_mostrar_ubicacion = fields.Boolean(related="company_id.gruas_mostrar_ubicacion", readonly=False)
    gruas_ocultar_modelo = fields.Boolean(related="company_id.gruas_ocultar_modelo", readonly=False)
    gruas_ocultar_empleados = fields.Boolean(related="company_id.gruas_ocultar_empleados", readonly=False)
    gruas_bitacora_nueva = fields.Boolean(related="company_id.gruas_bitacora_nueva", readonly=False)
    gruas_solo_admin_elimina = fields.Boolean(related="company_id.gruas_solo_admin_elimina", readonly=False)
    gruas_exigir_perfil = fields.Boolean(related="company_id.gruas_exigir_perfil", readonly=False)
