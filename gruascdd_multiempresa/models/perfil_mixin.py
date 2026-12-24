from odoo import _, api, models
from odoo.exceptions import AccessError

from .res_users import ADMINISTRADOR, CONSULTA, SIN_PERFIL


class PerfilMixin(models.AbstractModel):
    """Revisa el perfil antes que los grupos.

    Los permisos de Odoo se suman: un grupo no puede quitar lo que otro concede.
    Por eso la revisión va en check_access_rights y check_access_rule, por donde
    pasa toda creación, edición y eliminación, en pantalla, al importar y por
    conexión externa. Los procesos con sudo() no se limitan.
    """
    _name = "gruascdd.perfil.mixin"
    _description = "Revisión de perfil"

    # Los catálogos solo los modifica Administrador, cuando la persona tiene perfil.
    _perfil_catalogo = False

    def _perfil_empresa(self):
        """Empresa cuyas opciones aplican al registro."""
        return self.company_id if "company_id" in self._fields else self.env["res.company"]

    def _perfil_exento(self):
        """Registros a los que no aplican las opciones de la empresa."""
        return False

    @api.model
    def _perfil_motivo(self, operation):
        """Por qué el perfil no permite la operación en este modelo, o False si la permite."""
        if operation == "read" or self.env.su:
            return False
        perfil = self.env.user._gruas_perfil()
        if perfil in (SIN_PERFIL, ADMINISTRADOR):
            return False
        if perfil == CONSULTA:
            return _("Tu perfil es Consulta: puedes ver estos registros, pero no crearlos, modificarlos ni eliminarlos.")
        if self._perfil_catalogo:
            return _("Solo un Administrador puede modificar este catálogo.")
        return False

    def _perfil_motivo_registros(self, operation):
        """Lo mismo para estos registros, según las opciones de la empresa de cada uno."""
        if operation == "read" or self.env.su:
            return False
        usuario = self.env.user
        # Portal y visitantes quedan fuera: la opción solo revisa usuarios internos.
        if usuario.share or usuario._gruas_perfil() != SIN_PERFIL:
            return False
        for registro in self.sudo():
            empresa = registro._perfil_empresa() or self.env.company.sudo()
            if empresa.gruas_exigir_perfil and not registro._perfil_exento():
                return _("%s exige un perfil para crear, modificar o eliminar. Pide a tu administrador que te asigne uno.",
                         empresa.name)
        return False

    @api.model
    def check_access_rights(self, operation, raise_exception=True):
        motivo = self._perfil_motivo(operation)
        if motivo:
            if raise_exception:
                raise AccessError(motivo)
            return False
        return super().check_access_rights(operation, raise_exception)

    def check_access_rule(self, operation):
        self._perfil_revisar(operation)
        return super().check_access_rule(operation)

    def _perfil_revisar(self, operation):
        motivo = self._perfil_motivo_registros(operation)
        if motivo:
            raise AccessError(motivo)

    def write(self, vals):
        res = super().write(vals)
        # Otra vez al final: el cambio pudo llevar el registro a una empresa que exige perfil.
        self._perfil_revisar("write")
        return res
