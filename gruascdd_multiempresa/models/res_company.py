from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # Todas nacen apagadas: una empresa sin opciones encendidas trabaja como antes del módulo.
    gruas_mostrar_ubicacion = fields.Boolean(
        string='Mostrar "Ubicación" en lugar de "Pozo"',
        help='En las tareas de esta empresa, el campo "Pozo" se muestra como "Ubicación". El dato es el mismo.',
    )
    gruas_ocultar_modelo = fields.Boolean(
        string='Ocultar "Modelo de la grúa"',
        help="No se muestra en las tareas de esta empresa. El dato se conserva.",
    )
    gruas_ocultar_empleados = fields.Boolean(
        string='Ocultar "Empleados"',
        help='No encender mientras la app de Servicio Externo de esta empresa use "Empleados" para mostrar '
             "las tareas de cada persona, ni mientras la bitácora se capture en Odoo.",
    )
    gruas_bitacora_nueva = fields.Boolean(
        string="Usar la bitácora nueva en Odoo",
        help="Por ahora solo guarda la elección. La bitácora nueva se entrega en la siguiente etapa.",
    )
    gruas_solo_admin_elimina = fields.Boolean(
        string="Solo Administrador elimina",
        help="Quien no tenga perfil tampoco puede eliminar tareas, bitácora, diésel, horómetro ni odómetro "
             "de esta empresa. Con perfil, solo Administrador elimina, esté o no encendida.",
    )
    gruas_exigir_perfil = fields.Boolean(
        string="Exigir perfil",
        help="Los usuarios internos sin perfil solo pueden leer los registros de esta empresa. "
             "No encender hasta que todas las personas y los usuarios de las apps tengan perfil.",
    )
