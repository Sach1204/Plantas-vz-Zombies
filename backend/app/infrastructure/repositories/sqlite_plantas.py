from app.domain.entities.especie import Especie
from app.domain.entities.planta import Planta
from app.domain.entities.usuario_id import UsuarioId
from app.domain.ports.salida import PlantasPort


class SQLitePlantas(PlantasPort):
    def __init__(self, base_datos):
        self.base_datos = base_datos

    def guardar(self, planta):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                """
                INSERT INTO plantas
                    (id, nombre, especie, propietario_id, dispositivo_id, version_token, device_key_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    planta.id,
                    planta.nombre.strip(),
                    planta.especie.nombre,
                    planta.propietario_id,
                    planta.dispositivo_id,
                    planta.version_token,
                    planta.device_key_hash,
                ),
            )

    def obtener(self, planta_id):
        with self.base_datos.conectar() as conexion:
            fila = conexion.execute(
                "SELECT * FROM plantas WHERE id = ?",
                (planta_id,),
            ).fetchone()
        return self._a_planta(fila) if fila else None

    def listar_por_usuario(self, usuario_id):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                "SELECT * FROM plantas WHERE propietario_id = ? ORDER BY nombre",
                (usuario_id,),
            ).fetchall()
        return [self._a_planta(fila) for fila in filas]

    def listar_visibles_por_usuario(self, usuario_id):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                """
                SELECT DISTINCT p.* FROM plantas p
                LEFT JOIN colaboradores c ON c.planta_id = p.id
                WHERE p.propietario_id = ? OR c.usuario_id = ?
                ORDER BY p.nombre
                """,
                (str(usuario_id), str(usuario_id)),
            ).fetchall()
        return [self._a_planta(fila) for fila in filas]

    def obtener_por_dispositivo(self, dispositivo_id):
        with self.base_datos.conectar() as conexion:
            fila = conexion.execute(
                "SELECT * FROM plantas WHERE dispositivo_id = ?",
                (dispositivo_id,),
            ).fetchone()
        return self._a_planta(fila) if fila else None

    def ultima_por_usuario(self, usuario_id):
        with self.base_datos.conectar() as conexion:
            fila = conexion.execute(
                """
                SELECT * FROM plantas
                WHERE propietario_id = ?
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (str(usuario_id),),
            ).fetchone()
        return self._a_planta(fila) if fila else None

    def actualizar_device_key(self, planta_id, device_key_hash):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                "UPDATE plantas SET device_key_hash = ? WHERE id = ?",
                (device_key_hash, planta_id),
            )

    def actualizar(self, planta):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                """
                UPDATE plantas
                SET nombre = ?, especie = ?
                WHERE id = ?
                """,
                (planta.nombre.strip(), planta.especie.nombre, planta.id),
            )

    def eliminar(self, planta_id):
        with self.base_datos.conectar() as conexion:
            conexion.execute("DELETE FROM lecturas WHERE planta_id = ?", (planta_id,))
            conexion.execute("DELETE FROM colaboradores WHERE planta_id = ?", (planta_id,))
            conexion.execute("DELETE FROM actividades WHERE planta_id = ?", (planta_id,))
            conexion.execute("DELETE FROM plantas WHERE id = ?", (planta_id,))

    def incrementar_version_token(self, planta_id):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                "UPDATE plantas SET version_token = version_token + 1 WHERE id = ?",
                (planta_id,),
            )
            fila = conexion.execute(
                "SELECT version_token FROM plantas WHERE id = ?",
                (planta_id,),
            ).fetchone()
        return int(fila["version_token"]) if fila else None

    @staticmethod
    def _a_planta(fila):
        return Planta(
            id=fila["id"],
            nombre=fila["nombre"],
            especie=Especie(fila["especie"]),
            propietario_id=UsuarioId(fila["propietario_id"]),
            dispositivo_id=fila["dispositivo_id"],
            version_token=int(fila["version_token"]),
            device_key_hash=fila["device_key_hash"] or "",
        )
