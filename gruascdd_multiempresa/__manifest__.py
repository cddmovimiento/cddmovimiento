# -*- coding: utf-8 -*-
{
    "name": "Operación por empresa CDD e ITC",
    "summary": "Opciones, separación de registros, perfiles y límite de borrado por empresa.",
    "author": "Ezzquad",
    "website": "https://ezzquad.com",
    "category": "Hidden/Tools",
    "version": "17.0.1.0.0",
    "license": "OPL-1",
    "depends": [
        "gruascdd",
        "gruascdd_fleet",
        "gruascdd_report",
        "gruascdd_acceso_apps",
    ],
    "data": [
        "security/reglas_empresa.xml",
        "views/res_config_settings.xml",
        "views/project_task.xml",
        "views/registros_flota.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
