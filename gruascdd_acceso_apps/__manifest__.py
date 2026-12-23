# -*- coding: utf-8 -*-
{
    "name": "Acceso de apps CDD e ITC",
    "summary": "Permisos mínimos para las cuentas con las que las apps entran a Odoo.",
    "author": "Ezzquad",
    "website": "https://ezzquad.com",
    "category": "Hidden/Tools",
    "version": "17.0.1.0.0",
    "license": "OPL-1",
    # advanced_web_domain_widget: debe cargarse antes, porque aquí se corrigen sus dos funciones.
    # nomina_cfdi: define no_empleado. gruascdd (por gruascdd_fleet): define type_employee.
    "depends": [
        "advanced_web_domain_widget",
        "gruascdd_fleet",
        "sale_project",
        "nomina_cfdi",
    ],
    "data": [
        "security/acceso_apps_groups.xml",
        "security/ir.model.access.csv",
        "security/acceso_apps_rules.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
