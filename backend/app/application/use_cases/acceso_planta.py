from app.domain.entities.usuario_id import UsuarioId
from app.domain.exceptions import AccesoDenegado, RecursoNoEncontrado


class VerificarAccesoPlanta:
    """Permite leer una planta a su propietario y a los colaboradores que aceptaron."""

    def __init__(self, plantas, colaboradores):
        self.plantas = plantas
        self.colaboradores = colaboradores

    def ejecutar(self, planta_id, usuario_id: UsuarioId):
        planta = self.plantas.obtener(planta_id)
        if planta is None:
            raise RecursoNoEncontrado("PLANTA_NO_ENCONTRADA")
        if planta.propietario_id != usuario_id and not self.colaboradores.es_colaborador(
            planta_id, usuario_id
        ):
            raise AccesoDenegado("ACCESO_DENEGADO")
        return planta
