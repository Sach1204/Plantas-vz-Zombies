from app.domain.exceptions import TokenInvalido


class AutenticarDispositivo:
    def __init__(self, emisor_token, plantas):
        self.emisor_token = emisor_token
        self.plantas = plantas

    def ejecutar(self, token):
        claims = self.emisor_token.verificar(token, "dispositivo")
        dispositivo_id = claims.get("sub")
        planta = self.plantas.obtener_por_dispositivo(dispositivo_id)
        if planta is None or claims.get("planta_id") != planta.id:
            raise TokenInvalido("TOKEN_INVALIDO")
        if int(claims.get("ver", 0)) != planta.version_token:
            raise TokenInvalido("TOKEN_REVOCADO")
        return claims
