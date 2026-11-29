from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./agenda.db"
    puente_url: str = "http://127.0.0.1:3000"
    modo_envio: str = "simulador"
    panel_clave: str = ""


settings = Settings()

NEGOCIO = {
    "nombre": "The Lodge Barbería",
    "direccion": "Av. Vitacura 9254, local 3, Vitacura",
    "telefono": "+56 9 8879 5833",
    "horario": {
        0: ("09:00", "20:00"),
        1: ("09:00", "20:00"),
        2: ("09:00", "20:00"),
        3: ("09:00", "20:00"),
        4: ("09:00", "20:00"),
        5: ("11:00", "19:00"),
        6: None,
    },
    "intervalo_minutos": 30,
    "anticipacion_minutos": 30,
    "dias_a_mostrar": 6,
    "dias_a_buscar": 21,
    "expiracion_sesion_minutos": 15,
}
