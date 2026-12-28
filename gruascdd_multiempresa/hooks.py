from odoo import _
from odoo.exceptions import UserError

REGISTROS = {
    "fleet.vehicle.gas": "gas_id",
    "fleet.vehicle.hourmeter": "hourmeter_id",
}


def pre_init_hook(env):
    """No se instala encima de un campo de empresa creado por otro módulo."""
    campos = env["ir.model.fields"].sudo().search([
        ("model", "in", ["project.binnacle", *REGISTROS]), ("name", "=", "company_id"),
    ])
    if campos:
        raise UserError(_(
            "No se instaló: el campo company_id ya existe en %s. Lo creó otro módulo; "
            "hay que revisarlo antes de continuar.", ", ".join(campos.mapped("model"))))


def post_init_hook(env):
    """Llena la empresa de los registros existentes.

    Se hace en la base y no con write(), que en la bitácora vuelve a escribir
    diésel, horómetro y odómetro. Lo que no se puede determinar queda vacío.
    """
    env.flush_all()
    for modelo, campo in REGISTROS.items():
        _llenar_empresa(env, env[modelo]._table, campo)
    env.invalidate_all()


def _llenar_empresa(env, tabla, campo):
    # Un registro ligado a bitácoras de empresas distintas no toma ninguna de ellas.
    origen = f"""
        SELECT r.id, v.company_id AS unidad, b.tarea,
               CASE WHEN b.menor = b.mayor THEN b.menor END AS servicio
          FROM {tabla} r
          LEFT JOIN fleet_vehicle v ON v.id = r.vehicle_id
          LEFT JOIN (
                SELECT l.{campo} AS registro, min(l.parent_id) AS tarea,
                       min(COALESCE(t.company_id, p.company_id, s.company_id)) AS menor,
                       max(COALESCE(t.company_id, p.company_id, s.company_id)) AS mayor
                  FROM project_binnacle l
                  JOIN project_task t ON t.id = l.parent_id
                  LEFT JOIN project_project p ON p.id = t.project_id
                  LEFT JOIN sale_order s ON s.id = t.sale_order_id
                 WHERE l.{campo} > 0
                 GROUP BY l.{campo}) b ON b.registro = r.id"""
    env.cr.execute(f"""
        UPDATE {tabla} r SET company_id = COALESCE(o.unidad, o.servicio)
          FROM ({origen}) o WHERE o.id = r.id AND r.company_id IS NULL""")
    if tabla == "fleet_vehicle_gas":
        env.cr.execute(f"""
            UPDATE {tabla} r
               SET task_id = o.tarea, vehicle_company_id = o.unidad, task_company_id = o.servicio
              FROM ({origen}) o WHERE o.id = r.id""")


def uninstall_hook(env):
    """Odoo no recupera solo el texto anterior de un campo: se regresa a "Pozo"."""
    env.cr.execute("""
        UPDATE ir_model_fields SET field_description = jsonb_build_object('en_US', 'Pozo')
         WHERE model = 'project.task' AND name = 'pozo'""")
    env["ir.model.fields"].invalidate_model(["field_description"])
