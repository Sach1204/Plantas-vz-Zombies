from app.domain.entities.usuario_id import UsuarioId
from app.domain.ports.salida import ColaboradoresPort


class SQLiteColaboradores(ColaboradoresPort):
    def __init__(self, base_datos):
        self.base_datos = base_datos

    def agregar_colaborador(self, planta_id, usuario_id: UsuarioId, rol="CUIDADOR"):
        from datetime import datetime, timezone

        ahora = datetime.now(timezone.utc).isoformat()
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                """
                INSERT OR REPLACE INTO colaboradores (planta_id, usuario_id, rol, creado_en)
                VALUES (?, ?, ?, ?)
                """,
                (planta_id, str(usuario_id), rol, ahora),
            )

    def listar_colaboradores(self, planta_id):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                """
                SELECT usuario_id, rol, creado_en
                FROM colaboradores
                WHERE planta_id = ?
                ORDER BY creado_en ASC
                """,
                (planta_id,),
            ).fetchall()
        return [
            {
                "usuario_id": UsuarioId(fila["usuario_id"]),
                "rol": fila["rol"],
                "creado_en": fila["creado_en"],
            }
            for fila in filas
        ]

    def es_colaborador(self, planta_id, usuario_id: UsuarioId):
        with self.base_datos.conectar() as conexion:
            fila = conexion.execute(
                """
                SELECT 1 FROM colaboradores
                WHERE planta_id = ? AND usuario_id = ?
                """,
                (planta_id, str(usuario_id)),
            ).fetchone()
        return fila is not None

    def crear_invitacion(self, planta_id, usuario_id: UsuarioId, invitado_por: UsuarioId, rol, creado_en):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                """
                INSERT INTO invitaciones
                    (planta_id, usuario_id, invitado_por, rol, estado, creado_en, respondida_en)
                VALUES (?, ?, ?, ?, 'PENDIENTE', ?, NULL)
                ON CONFLICT(planta_id, usuario_id) DO UPDATE SET
                    invitado_por = excluded.invitado_por,
                    rol = excluded.rol,
                    estado = 'PENDIENTE',
                    creado_en = excluded.creado_en,
                    respondida_en = NULL
                """,
                (planta_id, str(usuario_id), str(invitado_por), rol, creado_en),
            )

    def obtener_invitacion(self, planta_id, usuario_id: UsuarioId):
        with self.base_datos.conectar() as conexion:
            fila = conexion.execute(
                """
                SELECT planta_id, usuario_id, invitado_por, rol, estado, creado_en
                FROM invitaciones
                WHERE planta_id = ? AND usuario_id = ?
                """,
                (planta_id, str(usuario_id)),
            ).fetchone()
        return dict(fila) if fila else None

    def listar_invitaciones_usuario(self, usuario_id: UsuarioId):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                """
                SELECT i.planta_id, p.nombre AS planta_nombre, u.email AS invitado_por_email,
                       i.rol, i.creado_en
                FROM invitaciones i
                JOIN plantas p ON p.id = i.planta_id
                JOIN usuarios u ON u.id = i.invitado_por
                WHERE i.usuario_id = ? AND i.estado = 'PENDIENTE'
                ORDER BY i.creado_en DESC
                """,
                (str(usuario_id),),
            ).fetchall()
        return [dict(fila) for fila in filas]

    def listar_invitaciones_planta(self, planta_id):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                """
                SELECT i.planta_id, i.usuario_id, i.rol, i.creado_en,
                       u.email AS email
                FROM invitaciones i
                JOIN usuarios u ON u.id = i.usuario_id
                WHERE i.planta_id = ? AND i.estado = 'PENDIENTE'
                ORDER BY i.creado_en DESC
                """,
                (planta_id,),
            ).fetchall()
        return [dict(fila) for fila in filas]

    def responder_invitacion(self, planta_id, usuario_id: UsuarioId, estado, respondida_en):
        with self.base_datos.conectar() as conexion:
            cursor = conexion.execute(
                """
                UPDATE invitaciones
                SET estado = ?, respondida_en = ?
                WHERE planta_id = ? AND usuario_id = ? AND estado = 'PENDIENTE'
                """,
                (estado, respondida_en, planta_id, str(usuario_id)),
            )
        return cursor.rowcount > 0

    def registrar_actividad(self, planta_id, usuario_id: UsuarioId, accion, marca_temporal):
        with self.base_datos.conectar() as conexion:
            conexion.execute(
                """
                INSERT INTO actividades (planta_id, usuario_id, accion, marca_temporal)
                VALUES (?, ?, ?, ?)
                """,
                (planta_id, str(usuario_id), accion, marca_temporal),
            )

    def listar_actividades(self, planta_id, limite=20):
        with self.base_datos.conectar() as conexion:
            filas = conexion.execute(
                """
                SELECT id, planta_id, usuario_id, accion, marca_temporal
                FROM actividades
                WHERE planta_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (planta_id, limite),
            ).fetchall()
        return [
            {
                "id": fila["id"],
                "planta_id": fila["planta_id"],
                "usuario_id": UsuarioId(fila["usuario_id"]),
                "accion": fila["accion"],
                "marca_temporal": fila["marca_temporal"],
            }
            for fila in filas
        ]

