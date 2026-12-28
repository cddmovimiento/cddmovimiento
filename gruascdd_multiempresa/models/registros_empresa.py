import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.sql import column_exists, create_column

_logger = logging.getLogger(__name__)


def _id(valor):
    """gruascdd envía a veces el registro y a veces su número."""
    return getattr(valor, "id", valor) or False


class RegistroUnidadMixin(models.AbstractModel):
    """Empresa de las lecturas de una unidad: diésel y horómetro.

    Se guarda en cada registro. Si la unidad cambia de empresa, su historial no
    se mueve con ella.
    """
    _name = "gruascdd.registro.unidad.mixin"
    _inherit = "gruascdd.perfil.mixin"
    _description = "Registro de unidad con empresa"
    _perfil_opcion_borrado = True
    _perfil_archivar_exige_perfil = True

    # Sin valor por omisión: al instalar, Odoo lo pondría en todos los registros existentes.
    company_id = fields.Many2one("res.company", string="Empresa", index=True)
    active = fields.Boolean(string="Activo", default=True, help="Archivado, deja de contar como última lectura.")

    @api.model
    def _empresa_que_manda(self, unidad, tarea):
        """Primero la unidad y después la tarea de la bitácora que generó el registro."""
        return unidad.company_id or tarea._gruas_empresa()

    @api.model
    def _valores_empresa(self, unidad, tarea):
        """Datos de origen que guarda el modelo, además de la empresa que manda."""
        return {}

    @api.model_create_multi
    def create(self, vals_list):
        contexto = self.env.context
        nuevos = []
        for vals in vals_list:
            unidad = self.env["fleet.vehicle"].sudo().browse(
                _id(vals.get("vehicle_id") or contexto.get("default_vehicle_id")) or [])
            sin_tarea = self.env["project.task"].sudo()
            empresa = self._empresa_que_manda(unidad, sin_tarea).id or vals.get("company_id") or self.env.company.id
            nuevos.append({**vals, **self._valores_empresa(unidad, sin_tarea), "company_id": empresa})
        registros = super().create(nuevos)
        archivados = registros.filtered(lambda r: not r.active)
        if archivados:
            archivados._perfil_revisar_archivado({"active": True})
        return registros

    def write(self, vals):
        if "company_id" in vals and not vals["company_id"]:
            if self.sudo().filtered("company_id"):
                raise ValidationError(_("La empresa no puede quedar vacía."))
            # Un registro anterior al módulo que sigue sin empresa se puede editar.
            vals = {campo: valor for campo, valor in vals.items() if campo != "company_id"}
        cambian = self.browse()
        if "vehicle_id" in vals:
            cambian = self.filtered(lambda r: r.vehicle_id.id != _id(vals["vehicle_id"]))
        res = super().write(vals)
        for registro in cambian:
            registro._actualizar_origen(conservar="company_id" in vals)
        cambian._perfil_revisar("write")
        return res

    def _actualizar_origen(self, tarea=None, conservar=False):
        """Vuelve a tomar la empresa cuando se corrige la unidad o se conoce la tarea."""
        self.ensure_one()
        registro = self.sudo()
        tarea = tarea or registro._tarea_de_origen()
        valores = registro._valores_empresa(registro.vehicle_id, tarea)
        empresa = registro._empresa_que_manda(registro.vehicle_id, tarea)
        if empresa and not conservar:
            valores["company_id"] = empresa.id
        if valores:
            super(RegistroUnidadMixin, registro).write(valores)

    def _tarea_de_origen(self):
        return self.env["project.task"].sudo()


class FleetVehicleHourmeter(models.Model):
    _name = "fleet.vehicle.hourmeter"
    _inherit = ["gruascdd.registro.unidad.mixin", "fleet.vehicle.hourmeter"]


class FleetVehicleGas(models.Model):
    _name = "fleet.vehicle.gas"
    _inherit = ["gruascdd.registro.unidad.mixin", "fleet.vehicle.gas"]

    # Regla provisional: manda la unidad. El cliente no ha decidido qué empresa
    # manda cuando la unidad es de una y el servicio de otra, así que se guardan
    # las dos: cambiar _empresa_que_manda no perdería datos.
    task_id = fields.Many2one("project.task", string="Tarea", readonly=True, index="btree_not_null")
    vehicle_company_id = fields.Many2one("res.company", string="Empresa de la unidad", readonly=True)
    task_company_id = fields.Many2one("res.company", string="Empresa del servicio", readonly=True)
    empresa_cruzada = fields.Boolean(
        string="Caso cruzado", compute="_compute_empresa_cruzada", search="_search_empresa_cruzada",
        help="La unidad es de una empresa y el servicio de otra.")

    @api.model
    def _valores_empresa(self, unidad, tarea):
        return {
            "task_id": tarea.id,
            "vehicle_company_id": unidad.company_id.id,
            "task_company_id": tarea._gruas_empresa().id,
        }

    def _tarea_de_origen(self):
        return self.sudo().task_id

    @api.depends("vehicle_company_id", "task_company_id")
    def _compute_empresa_cruzada(self):
        for registro in self:
            unidad, servicio = registro.vehicle_company_id, registro.task_company_id
            registro.empresa_cruzada = bool(unidad and servicio and unidad != servicio)

    def _search_empresa_cruzada(self, operator, value):
        self.flush_model(["vehicle_company_id", "task_company_id"])
        self.env.cr.execute("SELECT id FROM fleet_vehicle_gas WHERE vehicle_company_id <> task_company_id")
        return _dominio_de_ids(self.env.cr, operator, value)


class ProjectBinnacle(models.Model):
    _name = "project.binnacle"
    _inherit = ["gruascdd.perfil.mixin", "project.binnacle"]
    _perfil_opcion_borrado = True

    # El nombre no se puede cambiar: CDD Servicio Externo ya lee y escribe "company_id".
    company_id = fields.Many2one(
        "res.company", string="Empresa", compute="_compute_company_id", store=True, readonly=False, index=True)
    empresa_cruzada = fields.Boolean(
        string="Caso cruzado", compute="_compute_empresa_cruzada", search="_search_empresa_cruzada",
        help="La unidad es de una empresa y la tarea de otra.")

    def _auto_init(self):
        # Se llena aquí, antes de que Odoo lo calcule registro por registro.
        cr = self.env.cr
        if not column_exists(cr, self._table, "company_id"):
            create_column(cr, self._table, "company_id", "int4")
            cr.execute("""
                UPDATE project_binnacle b SET company_id = COALESCE(t.company_id, p.company_id, s.company_id)
                  FROM project_task t
                  LEFT JOIN project_project p ON p.id = t.project_id
                  LEFT JOIN sale_order s ON s.id = t.sale_order_id
                 WHERE t.id = b.parent_id""")
        return super()._auto_init()

    @api.depends("parent_id.company_id", "parent_id.project_id.company_id", "parent_id.sale_order_id.company_id")
    def _compute_company_id(self):
        # La bitácora sigue a su tarea. Sin empresa en la tarea, conserva la que tenía.
        for linea in self:
            linea.company_id = linea.parent_id._gruas_empresa() or linea.company_id

    @api.depends("company_id", "vehicle_id.company_id")
    def _compute_empresa_cruzada(self):
        for linea in self:
            unidad = linea.vehicle_id.sudo().company_id
            linea.empresa_cruzada = bool(unidad and linea.company_id and unidad != linea.company_id)

    def _search_empresa_cruzada(self, operator, value):
        self.flush_model(["company_id", "vehicle_id"])
        self.env["fleet.vehicle"].flush_model(["company_id"])
        self.env.cr.execute("""
            SELECT b.id FROM project_binnacle b JOIN fleet_vehicle v ON v.id = b.vehicle_id
             WHERE b.company_id <> v.company_id""")
        return _dominio_de_ids(self.env.cr, operator, value)

    def _manda_la_tarea(self, tarea, enviada):
        """Empresa que se guarda. Si la enviada no coincide con la tarea, no se rechaza: solo se anota."""
        empresa = tarea._gruas_empresa().id
        if empresa and enviada and enviada != empresa:
            _logger.warning(
                "Bitácora de la tarea %s: se recibió la empresa %s y se guardó la de la tarea, %s.",
                tarea.id, enviada, empresa)
        return empresa or enviada

    @api.model_create_multi
    def create(self, vals_list):
        if not vals_list:
            return self.browse()
        # Antes que gruascdd, que primero genera diésel, horómetro y odómetro con sudo().
        self.check_access_rights("create")
        nuevos = []
        for vals in vals_list:
            tarea = self.env["project.task"].sudo().browse(
                _id(vals.get("parent_id") or self.env.context.get("default_parent_id")) or [])
            empresa = self._manda_la_tarea(tarea, _id(vals.get("company_id"))) if tarea else _id(vals.get("company_id"))
            nuevos.append({**vals, "company_id": empresa or self.env.company.id})
        lineas = super().create(nuevos)
        if isinstance(lineas, list):
            # gruascdd devuelve una lista cuando se crean varias.
            lineas = self.browse([linea.id for linea in lineas])
        for linea in lineas.sudo():
            # gruascdd genera estos registros sin decir de qué tarea vienen.
            for modelo, campo in (("fleet.vehicle.gas", "gas_id"), ("fleet.vehicle.hourmeter", "hourmeter_id")):
                registro = self.env[modelo].sudo().browse(linea[campo]).exists()
                if registro:
                    registro._actualizar_origen(tarea=linea.parent_id)
        return lineas

    # gruascdd marca write y unlink con @api.model y por eso no se pueden llamar
    # con ids por conexión externa. Se conserva la marca: quitarla permitiría a
    # las apps modificar y borrar bitácoras.
    @api.model
    def write(self, vals):
        self.check_access_rights("write")
        self.check_access_rule("write")
        # gruascdd actualiza las lecturas que generó; que las encuentre aunque estén archivadas.
        self = self.with_context(active_test=False)
        if "company_id" not in vals:
            return super(ProjectBinnacle, self).write(vals)
        vals = dict(vals)
        enviada = _id(vals.pop("company_id"))
        if not enviada and self.sudo().filtered("company_id"):
            raise ValidationError(_("La empresa de la bitácora no puede quedar vacía."))
        res = super(ProjectBinnacle, self).write(vals) if vals else True
        for linea in self:
            empresa = self._manda_la_tarea(linea.sudo().parent_id, enviada)
            if empresa and empresa != linea.sudo().company_id.id:
                # Directo a Odoo: el write de gruascdd volvería a escribir
                # fechas y valores de diésel, horómetro y odómetro.
                models.Model.write(linea, {"company_id": empresa})
                linea._perfil_revisar("write")
        return res

    @api.model
    def unlink(self):
        # Antes que gruascdd, que primero borra las lecturas con sudo().
        self.check_access_rights("unlink")
        self.check_access_rule("unlink")
        return super(ProjectBinnacle, self.with_context(active_test=False)).unlink()


def _dominio_de_ids(cr, operator, value):
    ids = [fila[0] for fila in cr.fetchall()]
    return [("id", "in" if (operator == "=") == bool(value) else "not in", ids)]
