import asyncio
from fastapi import FastAPI, Request, Response, BackgroundTasks, Depends
from sqlalchemy.orm import Session
from app.database import engine, Base, SessionLocal, get_db
from app.state_machine import procesar_mensaje
from app.models import MensajeLog, Reserva

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Bot Reservas WhatsApp")

def tarea_segundo_plano(telefono: str, contenido: str):
    print(f"[BOT] Mensaje de {telefono}: {contenido}")
    db = SessionLocal()
    try:
        db.add(MensajeLog(telefono=telefono, direccion="ENTRANTE", contenido=contenido))
        db.commit()
        asyncio.run(procesar_mensaje(db, telefono, contenido))
    except Exception as e:
        print(f"[ERROR BOT] {e}")
    finally:
        db.close()

@app.post("/webhook")
async def recibir_mensaje(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()

    if data.get("event") != "message":
        return Response(status_code=200)

    payload = data.get("payload", {})
    if payload.get("fromMe"):
        return Response(status_code=200)

    remitente = payload.get("from", "")
    if remitente.endswith("@g.us"):
        return Response(status_code=200)

    telefono = remitente.replace("@c.us", "").replace("@s.whatsapp.net", "")
    texto = (payload.get("body") or "").strip()

    if telefono and texto:
        background_tasks.add_task(tarea_segundo_plano, telefono, texto)

    return Response(status_code=200)

@app.get("/mensajes")
def listar_mensajes(db: Session = Depends(get_db)):
    return db.query(MensajeLog).order_by(MensajeLog.id.desc()).limit(50).all()

@app.get("/reservas")
def listar_reservas(db: Session = Depends(get_db)):
    return db.query(Reserva).order_by(Reserva.fecha_inicio.desc()).all()