from odoo import models

MIXIN = "gruascdd.perfil.mixin"


class FleetVehicle(models.Model):
    _name = "fleet.vehicle"
    _inherit = [MIXIN, "fleet.vehicle"]


class FleetVehicleOdometer(models.Model):
    _name = "fleet.vehicle.odometer"
    _inherit = [MIXIN, "fleet.vehicle.odometer"]
    _perfil_opcion_borrado = True

    def _perfil_empresa(self):
        return self.vehicle_id.company_id


class FleetVehicleLogServices(models.Model):
    _name = "fleet.vehicle.log.services"
    _inherit = [MIXIN, "fleet.vehicle.log.services"]


class FleetVehicleBinnacleServices(models.Model):
    _name = "fleet.vehicle.binnacle.services"
    _inherit = [MIXIN, "fleet.vehicle.binnacle.services"]
    _perfil_limita_borrado = False

    def _perfil_empresa(self):
        return self.parent_id.company_id


class FleetVehicleVerificationList(models.Model):
    _name = "fleet.vehicle.verification.list"
    _inherit = [MIXIN, "fleet.vehicle.verification.list"]
    _perfil_limita_borrado = False

    def _perfil_empresa(self):
        return self.parent_id.company_id


class FleetVehicleFailureList(models.Model):
    _name = "fleet.vehicle.failure.list"
    _inherit = [MIXIN, "fleet.vehicle.failure.list"]
    _perfil_limita_borrado = False

    def _perfil_empresa(self):
        return self.parent_id.company_id


# Catálogos. No son de una empresa: con "Exigir perfil" cuenta la activa.

class FleetServicesConfig(models.Model):
    _name = "fleet.services.config"
    _inherit = [MIXIN, "fleet.services.config"]
    _perfil_catalogo = True


class FleetServiceChecklist(models.Model):
    _name = "fleet.service.checklist"
    _inherit = [MIXIN, "fleet.service.checklist"]
    _perfil_catalogo = True


class FleetFailureConfig(models.Model):
    _name = "fleet.failure.config"
    _inherit = [MIXIN, "fleet.failure.config"]
    _perfil_catalogo = True
