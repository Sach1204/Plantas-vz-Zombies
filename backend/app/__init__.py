import os
import secrets
from pathlib import Path

from flask import Flask
from flask_cors import CORS

from app.application.use_cases.acceso_planta import VerificarAccesoPlanta
from app.application.use_cases.autenticar_dispositivo import AutenticarDispositivo
from app.application.use_cases.consultar_estado import ConsultarEstado
from app.application.use_cases.consultar_historial import ConsultarHistorial
from app.application.use_cases.crear_planta import CrearPlanta
from app.application.use_cases.editar_planta import EditarPlanta
from app.application.use_cases.eliminar_planta import EliminarPlanta
from app.application.use_cases.gestionar_colaboradores import (
    AceptarInvitacion,
    InvitarColaborador,
    ListarActividades,
    ListarEquipoCuidado,
    ListarInvitaciones,
    ListarInvitacionesPlanta,
    RechazarInvitacion,
    RegistrarActividad,
)
from app.application.use_cases.iniciar_sesion import IniciarSesion
from app.application.use_cases.listar_especies import ListarEspecies
from app.application.use_cases.listar_plantas import ListarPlantas
from app.application.use_cases.obtener_credenciales_planta import ObtenerCredencialesPlanta
from app.application.use_cases.obtener_token_dispositivo import ObtenerTokenDispositivo
from app.application.use_cases.recuperar_contrasena import RecuperarContrasena
from app.application.use_cases.registrar_lectura import RegistrarLectura
from app.application.use_cases.registrar_usuario import RegistrarUsuario
from app.application.use_cases.sincronizar_configuracion_dispositivo import (
    SincronizarConfiguracionDispositivo,
)
from app.domain.services.evaluador_planta import EvaluadorPlanta
from app.domain.services.recomendador import Recomendador
from app.domain.services.validador_de_estado import ValidadorDeEstado
from app.infrastructure.database import SQLiteDatabase
from app.infrastructure.repositories.csv_referencia_plantas import CSVReferenciaPlantas
from app.infrastructure.repositories.sqlite_colaboradores import SQLiteColaboradores
from app.infrastructure.repositories.sqlite_historial import SQLiteHistorialLecturas
from app.infrastructure.repositories.sqlite_plantas import SQLitePlantas
from app.infrastructure.repositories.sqlite_referencia import (
    SQLiteTablaReferencia,
    cargar_referencias_iniciales,
)
from app.infrastructure.repositories.sqlite_usuarios import SQLiteUsuarios
from app.infrastructure.security.device_config_writer import (
    EscritorConfiguracionDispositivo,
)
from app.infrastructure.security.jwt_tokens import JwtTokenService
from app.infrastructure.security.password_hasher import WerkzeugHashContrasenas
from app.presentation.controllers.api_front import api_front_bp
from app.presentation.controllers.api_dispositivos import api_dispositivos_bp
from app.presentation.controllers.socket_controller import (
    inicializar_socketio,
)
from app.presentation.errors import configurar_manejadores_errores


APP_DIR = Path(__file__).resolve().parent
CSV_PATH = APP_DIR / "infrastructure" / "data" / "plantas.csv"
JWT_SECRET_PATH = APP_DIR / "infrastructure" / "data" / "jwt_secret.key"
DEVICE_CONFIG_PATH = (
    APP_DIR.parent.parent / "arduino" / "matera_esp32" / "config.h"
)


def _cargar_o_crear_secreto(ruta):
    ruta = Path(ruta)
    if ruta.exists():
        secreto = ruta.read_text(encoding="utf-8").strip()
        if secreto:
            return secreto
    ruta.parent.mkdir(parents=True, exist_ok=True)
    secreto = secrets.token_urlsafe(48)
    ruta.write_text(secreto, encoding="utf-8")
    try:
        ruta.chmod(0o600)
    except OSError:
        pass
    return secreto


def create_app(configuracion=None):
    app = Flask(__name__)
    CORS(app)

    app.config.from_mapping(
        DATABASE_PATH=os.environ.get(
            "MATERA_DATABASE_PATH",
            str(APP_DIR / "infrastructure" / "data" / "matera.sqlite3"),
        ),
        REFERENCE_ADAPTER=os.environ.get("MATERA_REFERENCE_ADAPTER", "csv"),
        JWT_SECRET=os.environ.get("MATERA_JWT_SECRET"),
        JWT_SECRET_PATH=os.environ.get(
            "MATERA_JWT_SECRET_PATH",
            str(JWT_SECRET_PATH),
        ),
        DEVICE_CONFIG_PATH=os.environ.get(
            "MATERA_DEVICE_CONFIG_PATH",
            str(DEVICE_CONFIG_PATH),
        ),
    )
    if configuracion:
        app.config.update(configuracion)
    if not app.config["JWT_SECRET"]:
        app.config["JWT_SECRET"] = _cargar_o_crear_secreto(
            app.config["JWT_SECRET_PATH"]
        )

    base_datos = SQLiteDatabase(app.config["DATABASE_PATH"])
    referencia_csv = CSVReferenciaPlantas(str(CSV_PATH))
    tipo_referencia = app.config["REFERENCE_ADAPTER"].lower()
    if tipo_referencia == "csv":
        referencias = referencia_csv
    elif tipo_referencia == "sqlite":
        cargar_referencias_iniciales(base_datos, referencia_csv)
        referencias = SQLiteTablaReferencia(base_datos)
    else:
        raise ValueError("MATERA_REFERENCE_ADAPTER debe ser csv o sqlite")

    plantas = SQLitePlantas(base_datos)
    historial = SQLiteHistorialLecturas(base_datos)
    usuarios = SQLiteUsuarios(base_datos)
    colaboradores = SQLiteColaboradores(base_datos)
    emisor_token = JwtTokenService(app.config["JWT_SECRET"])
    escritor_dispositivo = EscritorConfiguracionDispositivo(
        app.config["DEVICE_CONFIG_PATH"]
    )
    hash_contrasenas = WerkzeugHashContrasenas()
    validador = ValidadorDeEstado(EvaluadorPlanta(), Recomendador())

    acceso_planta = VerificarAccesoPlanta(plantas, colaboradores)

    app.extensions["jwt_tokens"] = emisor_token
    app.extensions["matera"] = {
        "referencias": referencias,
        "historial": historial,
        "autenticar_dispositivo": AutenticarDispositivo(emisor_token, plantas),
        "listar_especies": ListarEspecies(referencias),
        "listar_plantas": ListarPlantas(plantas),
        "verificar_acceso_planta": acceso_planta,
        "registrar_lectura": RegistrarLectura(
            plantas,
            referencias,
            historial,
            validador,
        ),
        "consultar_estado": ConsultarEstado(
            plantas,
            referencias,
            historial,
            validador,
            acceso_planta,
        ),
        "consultar_historial": ConsultarHistorial(plantas, historial, acceso_planta),
        "crear_planta": CrearPlanta(
            plantas,
            referencias,
            emisor_token,
            escritor_dispositivo,
        ),
        "obtener_credenciales_planta": ObtenerCredencialesPlanta(
            plantas,
            emisor_token,
            escritor_dispositivo,
        ),
        "obtener_token_dispositivo": ObtenerTokenDispositivo(plantas, emisor_token),
        "sincronizar_configuracion_dispositivo": SincronizarConfiguracionDispositivo(
            plantas,
            emisor_token,
            escritor_dispositivo,
        ),
        "editar_planta": EditarPlanta(plantas, referencias),
        "eliminar_planta": EliminarPlanta(plantas),
        "invitar_colaborador": InvitarColaborador(plantas, usuarios, colaboradores),
        "aceptar_invitacion": AceptarInvitacion(plantas, colaboradores),
        "rechazar_invitacion": RechazarInvitacion(colaboradores),
        "listar_invitaciones": ListarInvitaciones(colaboradores),
        "listar_invitaciones_planta": ListarInvitacionesPlanta(plantas, colaboradores),
        "listar_equipo_cuidado": ListarEquipoCuidado(plantas, usuarios, colaboradores),
        "registrar_actividad": RegistrarActividad(plantas, colaboradores),
        "listar_actividades": ListarActividades(plantas, usuarios, colaboradores),
        "recuperar_contrasena": RecuperarContrasena(usuarios, hash_contrasenas),
        "registrar_usuario": RegistrarUsuario(
            usuarios,
            hash_contrasenas,
            emisor_token,
        ),
        "iniciar_sesion": IniciarSesion(
            usuarios,
            hash_contrasenas,
            emisor_token,
        ),
    }
    app.register_blueprint(api_front_bp)
    app.register_blueprint(api_dispositivos_bp)
    configurar_manejadores_errores(app)
    inicializar_socketio(app)

    return app