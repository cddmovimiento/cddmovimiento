from odoo import Command

GRUPO = "gruascdd_acceso_apps.group_acceso_apps"
PERMITIDOS = {
    "cdd_app.servicio_externo.min_version": "2.0.1",
    "cdd_app.servicio_externo.store_url": "https://example.com/se",
    "cdd_app.flota.min_version": "3.0.1",
    "cdd_app.flota.store_url": "https://example.com/flota",
}
SECRETO = "prueba.clave_ficticia"


class DatosAcceso:
    """Datos ficticios: dos empresas, una cuenta de app y un usuario interno."""

    @classmethod
    def preparar_datos(cls):
        env = cls.env
        cls.empresa_a = env["res.company"].create({"name": "Empresa ficticia A"})
        cls.empresa_b = env["res.company"].create({"name": "Empresa ficticia B"})
        base = [env.ref("base.group_user").id, env.ref("project.group_project_user").id]
        cls.app = cls._usuario("app_ficticia", base + [env.ref(GRUPO).id])
        cls.interno = cls._usuario("interno_ficticio", base)

        parametros = env["ir.config_parameter"].sudo()
        for clave, valor in PERMITIDOS.items():
            parametros.set_param(clave, valor)
        parametros.set_param(SECRETO, "valor-secreto")

        cls.empleado = env["hr.employee"].create({
            "name": "Empleado ficticio",
            "company_id": cls.empresa_a.id,
            "no_empleado": "F-001",
            "type_employee": "gruero",
            "no_cuenta": "000000",
            "rfc": "XAXX010101000",
            "work_email": "empleado@example.com",
        })
        marca = env["fleet.vehicle.model.brand"].create({"name": "Marca ficticia"})
        modelo = env["fleet.vehicle.model"].create({"name": "Modelo ficticio", "brand_id": marca.id})
        cls.unidad = env["fleet.vehicle"].create({
            "model_id": modelo.id, "license_plate": "FIC-1", "company_id": cls.empresa_a.id,
        })
        cls.tipo_falla = env["fleet.service.type"].create({"name": "Fallas", "category": "service"})

        cls.producto = env["product.product"].create({"name": "Servicio ficticio", "type": "service"})
        cls.proyecto = env["project.project"].create({
            "name": "Proyecto ficticio", "company_id": cls.empresa_a.id, "allow_billable": True,
        })
        cls.proyecto_b = env["project.project"].create({
            "name": "Proyecto ficticio B", "company_id": cls.empresa_b.id, "allow_billable": True,
        })
        cls.pedido_con_tarea = cls._pedido(cls.empresa_a)
        cls.pedido_tarea_en_linea = cls._pedido(cls.empresa_a)
        cls.pedido_sin_tarea = cls._pedido(cls.empresa_a)
        cls.pedido_otra_empresa = cls._pedido(cls.empresa_b)
        cls.tarea = cls._tarea(cls.proyecto, cls.pedido_con_tarea)
        cls._tarea(cls.proyecto_b, cls.pedido_otra_empresa)
        cls.pedido_tarea_en_linea.order_line[0].task_id = cls.env["project.task"].create({
            "name": "Tarea ligada a la línea", "project_id": cls.proyecto.id,
        })
        env.flush_all()

    @classmethod
    def _usuario(cls, login, grupos):
        return cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": login,
            "login": login,
            "email": login + "@example.com",
            "tz": "America/Merida",
            "company_id": cls.empresa_a.id,
            "company_ids": [Command.set(cls.empresa_a.ids)],
            "groups_id": [Command.set(grupos)],
        })

    @classmethod
    def _pedido(cls, empresa):
        cliente = cls.env["res.partner"].create({"name": "Cliente ficticio"})
        return cls.env["sale.order"].with_company(empresa).create({
            "partner_id": cliente.id,
            "company_id": empresa.id,
            "order_line": [
                Command.create({"product_id": cls.producto.id, "name": "Línea 1"}),
                Command.create({"product_id": cls.producto.id, "name": "Línea 2"}),
            ],
        })

    @classmethod
    def _tarea(cls, proyecto, pedido):
        tarea = cls.env["project.task"].create({
            "name": "Tarea ficticia",
            "project_id": proyecto.id,
            "company_id": proyecto.company_id.id,
            "partner_id": pedido.partner_id.id,
            "employee_ids": [Command.set(cls.empleado.ids)],
        })
        # Igual que en gruascdd: la tarea apunta al pedido y no a una línea. Se
        # escribe directo porque Odoo 17, desde febrero de 2026, borra el pedido
        # de las tareas sin línea; así la prueba vale en cualquier versión.
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE project_task SET sale_order_id = %s WHERE id = %s", [pedido.id, tarea.id])
        cls.env.invalidate_all()
        return tarea

    @classmethod
    def _filtro_access_studio(cls, usuario, modelo, dominio, **permisos):
        """Registro de Access Studio que concede todo sobre un modelo."""
        permisos = permisos or {"read_right": True, "write_right": True, "create_right": True, "delete_right": True}
        registro = cls.env["access.management"].create({
            "name": "Filtro ficticio",
            "user_ids": [Command.set(usuario.ids)],
            "is_apply_on_without_company": True,
            "company_ids": [Command.set(usuario.company_ids.ids)],
            "access_domain_ah_ids": [Command.create({
                "model_id": cls.env["ir.model"]._get_id(modelo),
                "apply_domain": True,
                "domain": dominio,
                **permisos,
            })],
        })
        cls.env.flush_all()
        cls.env.registry.clear_cache()
        return registro
