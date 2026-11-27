from app.domain.entities.usuario_id import UsuarioId
from app.domain.ports.entrada import ConsultarHistorialPort


class ConsultarHistorial(ConsultarHistorialPort):
    def __init__(self, plantas, historial, acceso):
        self.plantas = plantas
        self.historial = historial
        self.acceso = acceso

    def ejecutar(self, planta_id, usuario_id: UsuarioId):
        self.acceso.ejecutar(planta_id, usuario_id)
        return self.historial.listar_por_planta(planta_id)
