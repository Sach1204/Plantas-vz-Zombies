import os

from app import create_app
from app.infrastructure.network.descubrimiento_backend import (
    iniciar_servidor_descubrimiento,
)
from app.presentation.controllers.socket_controller import socketio

app = create_app()

if __name__ == "__main__":
    depuracion = True
    # Con el recargador de Werkzeug solo el proceso hijo debe abrir el UDP.
    if not depuracion or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        iniciar_servidor_descubrimiento()
    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        debug=depuracion,
        allow_unsafe_werkzeug=True,
    )
