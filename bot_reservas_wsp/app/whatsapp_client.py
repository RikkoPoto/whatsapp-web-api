import httpx

from app.config import settings
from app.database import SessionLocal
from app.models import MensajeLog


def _solo_digitos(telefono: str) -> str:
    return "".join(c for c in telefono if c.isdigit())


def registrar_mensaje(telefono: str, direccion: str, contenido: str):
    db = SessionLocal()
    try:
        db.add(MensajeLog(telefono=telefono, direccion=direccion, contenido=contenido))
        db.commit()
    finally:
        db.close()


async def enviar_texto(telefono: str, texto: str):
    registrar_mensaje(telefono, "SALIENTE", texto)
    if settings.modo_envio == "simulador":
        return
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                f"{settings.puente_url}/api/sendText",
                json={"chatId": _solo_digitos(telefono), "text": texto},
            )
            if r.status_code >= 400:
                print(f"[PUENTE ERROR] {r.status_code}: {r.text}")
    except httpx.HTTPError as e:
        print(f"[PUENTE NO DISPONIBLE] {e}")
