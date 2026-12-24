from odoo import _, api, models
from odoo.exceptions import AccessError

from .res_users import ADMINISTRADOR, CONSULTA, SIN_PERFIL, SUPERVISOR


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
    # Con perfil, solo Administrador elimina. No aplica a las líneas de un
    # servicio, que Operador y Supervisor administran como parte de él.
    _perfil_limita_borrado = True
    # La opción "Solo Administrador elimina" alcanza también a quien no tiene perfil.
    _perfil_opcion_borrado = False
    # Quién archiva sin tener perfil: igual que antes, salvo donde archivar es nuevo.
    _perfil_archivar_exige_perfil = False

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
        if operation == "unlink" and self._perfil_limita_borrado:
            return self._perfil_mensaje_borrado()
        return False

    @api.model
    def _perfil_mensaje_borrado(self):
        return _("Solo un Administrador puede eliminar. Puedes pedir que se archive.")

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
            exigir = empresa.gruas_exigir_perfil
            borrado = operation == "unlink" and self._perfil_opcion_borrado and empresa.gruas_solo_admin_elimina
            if not (exigir or borrado) or registro._perfil_exento():
                continue
            if borrado:
                return self._perfil_mensaje_borrado()
            if exigir:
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

    def _perfil_revisar_archivado(self, vals):
        if "active" not in vals or self.env.su:
            return
        activo = bool(vals["active"])
        if not self.sudo().filtered(lambda registro: registro.active != activo):
            return
        perfil = self.env.user._gruas_perfil()
        if perfil >= SUPERVISOR or (perfil == SIN_PERFIL and not self._perfil_archivar_exige_perfil):
            return
        raise AccessError(_("Solo un Supervisor o un Administrador puede archivar o recuperar registros."))

    def write(self, vals):
        self._perfil_revisar_archivado(vals)
        res = super().write(vals)
        # Otra vez al final: el cambio pudo llevar el registro a una empresa que exige perfil.
        self._perfil_revisar("write")
        return res
