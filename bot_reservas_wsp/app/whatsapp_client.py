import httpx
from app.config import settings
from app.database import SessionLocal
from app.models import MensajeLog

def _telefono_limpio(telefono: str) -> str:
    return "".join(c for c in telefono if c.isdigit())

def _registrar_mensaje(telefono: str, direccion: str, contenido: str):
    db = SessionLocal()
    try:
        db.add(MensajeLog(telefono=telefono, direccion=direccion, contenido=contenido))
        db.commit()
    finally:
        db.close()

async def enviar_texto(telefono: str, texto: str):
    url = f"{settings.waha_url}/api/sendText"
    payload = {
        "chatId": _telefono_limpio(telefono),
        "text": texto
    }
    _registrar_mensaje(telefono, "SALIENTE", texto)
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(url, json=payload)
        if r.status_code >= 400:
            print(f"[PUENTE WSP ERROR] {r.status_code}: {r.text}")

async def enviar_botones(telefono: str, texto: str, botones: list[dict], allow_back: bool = False):
    opciones = [{"id": b["id"], "title": b["title"]} for b in botones]
    await _enviar_menu(telefono, texto, opciones, allow_back=allow_back)

async def enviar_lista(telefono: str, texto: str, boton_txt: str, titulo_seccion: str, filas: list[dict], allow_back: bool = True):
    opciones = [
        {
            "id": f["id"],
            "title": f["title"],
            "description": f.get("description", "")
        }
        for f in filas
    ]
    await _enviar_menu(telefono, texto, opciones, allow_back=allow_back)

async def _enviar_menu(telefono: str, texto: str, opciones: list[dict], allow_back: bool = True):
    url = f"{settings.waha_url}/api/sendMenu"
    payload = {
        "chatId": _telefono_limpio(telefono),
        "text": texto,
        "options": opciones,
        "allowBack": allow_back
    }
    resumen_log = f"{texto}\n" + "\n".join(
        f"{i + 1}. {o['title']}" for i, o in enumerate(opciones)
    )
    _registrar_mensaje(telefono, "SALIENTE", resumen_log)
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(url, json=payload)
        if r.status_code >= 400:
            print(f"[PUENTE WSP ERROR] {r.status_code}: {r.text}")