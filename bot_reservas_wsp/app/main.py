from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.availability import a_chile
from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import Cliente, MensajeLog, Profesional, Reserva, Servicio, SesionChat
from app.panel import router as panel_router
from app.state_machine import procesar_mensaje
from app.whatsapp_client import registrar_mensaje

Base.metadata.create_all(bind=engine)

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Bot Reservas WhatsApp — The Lodge")
app.include_router(panel_router)


async def atender(telefono: str, texto: str, nombre: Optional[str]):
    print(f"[BOT] {telefono}: {texto}")
    registrar_mensaje(telefono, "ENTRANTE", texto)
    db = SessionLocal()
    try:
        await procesar_mensaje(db, telefono, texto, nombre)
    except Exception as e:
        db.rollback()
        print(f"[ERROR BOT] {e!r}")
    finally:
        db.close()


@app.post("/webhook")
async def recibir_mensaje(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    if data.get("event") != "message":
        return Response(status_code=200)

    payload = data.get("payload", {})
    remitente = payload.get("from", "")
    if payload.get("fromMe") or remitente.endswith("@g.us"):
        return Response(status_code=200)

    telefono = "".join(c for c in remitente.split("@")[0] if c.isdigit())
    texto = (payload.get("body") or "").strip()
    nombre = (payload.get("name") or "").strip() or None

    if telefono and texto:
        background_tasks.add_task(atender, telefono, texto, nombre)
    return Response(status_code=200)


@app.get("/mensajes")
def listar_mensajes(db: Session = Depends(get_db)):
    return db.query(MensajeLog).order_by(MensajeLog.id.desc()).limit(50).all()


@app.get("/reservas")
def listar_reservas(db: Session = Depends(get_db)):
    reservas = db.query(Reserva).order_by(Reserva.fecha_inicio.desc()).all()
    resultado = []
    for r in reservas:
        servicio = db.get(Servicio, r.servicio_id)
        profesional = db.get(Profesional, r.profesional_id)
        resultado.append({
            "id": r.id,
            "cliente": r.nombre_cliente,
            "telefono": r.telefono_contacto,
            "whatsapp": r.telefono_cliente,
            "servicio": servicio.nombre if servicio else None,
            "profesional": profesional.nombre if profesional else None,
            "inicio": a_chile(r.fecha_inicio).strftime("%Y-%m-%d %H:%M"),
            "fin": a_chile(r.fecha_fin).strftime("%Y-%m-%d %H:%M"),
            "estado": r.estado,
            "pago": r.pago,
        })
    return resultado


@app.get("/clientes")
def listar_clientes(db: Session = Depends(get_db)):
    return [
        {"id": c.id, "nombre": c.nombre, "telefono": c.telefono, "whatsapp": c.wsp_id}
        for c in db.query(Cliente).order_by(Cliente.nombre).all()
    ]


@app.get("/simulador")
def simulador():
    return FileResponse(STATIC / "simulador.html")


@app.get("/simulador/mensajes")
def simulador_mensajes(telefono: str, desde: int = 0, db: Session = Depends(get_db)):
    mensajes = (
        db.query(MensajeLog)
        .filter(MensajeLog.telefono == telefono, MensajeLog.id > desde)
        .order_by(MensajeLog.id)
        .all()
    )
    return {
        "modo": settings.modo_envio,
        "mensajes": [
            {
                "id": m.id,
                "direccion": m.direccion,
                "contenido": m.contenido,
                "hora": a_chile(m.fecha).strftime("%H:%M"),
            }
            for m in mensajes
        ],
    }


@app.post("/simulador/reiniciar")
def simulador_reiniciar(telefono: str, db: Session = Depends(get_db)):
    db.query(MensajeLog).filter(MensajeLog.telefono == telefono).delete()
    db.query(SesionChat).filter(SesionChat.telefono == telefono).delete()
    db.commit()
    return {"ok": True}
