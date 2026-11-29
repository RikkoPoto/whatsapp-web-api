import hmac
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.availability import ZONA_CHILE, a_chile
from app.config import NEGOCIO, settings
from app.database import get_db
from app.models import Cliente, Profesional, Reserva, Servicio

STATIC = Path(__file__).parent / "static"
ESTADOS = {"CONFIRMADA", "ASISTIO", "NO_ASISTIO", "CANCELADA"}

router = APIRouter()


def verificar_clave(x_clave: Optional[str] = Header(default=None)):
    if not settings.panel_clave:
        return
    if not x_clave or not hmac.compare_digest(x_clave, settings.panel_clave):
        raise HTTPException(status_code=401, detail="Clave incorrecta")


class CambioEstado(BaseModel):
    estado: str


@router.get("/panel")
def panel():
    return FileResponse(STATIC / "panel.html")


@router.get("/panel/api/info", dependencies=[Depends(verificar_clave)])
def info(db: Session = Depends(get_db)):
    profesionales = db.query(Profesional).filter(Profesional.activo == True).order_by(Profesional.orden).all()
    return {
        "negocio": NEGOCIO["nombre"],
        "hoy": datetime.now(ZONA_CHILE).date().isoformat(),
        "profesionales": [{"id": p.id, "nombre": p.nombre} for p in profesionales],
    }


@router.get("/panel/api/reservas", dependencies=[Depends(verificar_clave)])
def reservas_del_dia(fecha: date, db: Session = Depends(get_db)):
    inicio = datetime.combine(fecha, datetime.min.time(), tzinfo=ZONA_CHILE)
    fin = inicio + timedelta(days=1)
    reservas = (
        db.query(Reserva)
        .filter(
            Reserva.fecha_inicio >= inicio.astimezone(timezone.utc),
            Reserva.fecha_inicio < fin.astimezone(timezone.utc),
        )
        .order_by(Reserva.fecha_inicio)
        .all()
    )
    servicios = {s.id: s for s in db.query(Servicio).all()}
    profesionales = {p.id: p for p in db.query(Profesional).all()}

    resultado = []
    for r in reservas:
        servicio = servicios.get(r.servicio_id)
        profesional = profesionales.get(r.profesional_id)
        resultado.append({
            "id": r.id,
            "hora": a_chile(r.fecha_inicio).strftime("%H:%M"),
            "hora_fin": a_chile(r.fecha_fin).strftime("%H:%M"),
            "cliente": r.nombre_cliente,
            "telefono": r.telefono_contacto,
            "servicio": servicio.nombre if servicio else "",
            "precio": servicio.precio if servicio else 0,
            "profesional_id": r.profesional_id,
            "profesional": profesional.nombre if profesional else "",
            "estado": r.estado,
        })
    return resultado


@router.post("/panel/api/reservas/{reserva_id}/estado", dependencies=[Depends(verificar_clave)])
def cambiar_estado(reserva_id: int, cambio: CambioEstado, db: Session = Depends(get_db)):
    if cambio.estado not in ESTADOS:
        raise HTTPException(status_code=400, detail="Estado no válido")
    reserva = db.get(Reserva, reserva_id)
    if not reserva:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    reserva.estado = cambio.estado
    db.commit()
    return {"ok": True, "estado": reserva.estado}


@router.get("/panel/api/clientes", dependencies=[Depends(verificar_clave)])
def clientes(db: Session = Depends(get_db)):
    ahora = datetime.now(timezone.utc)
    filas = []
    for c in db.query(Cliente).order_by(Cliente.nombre).all():
        reservas = db.query(Reserva).filter(Reserva.cliente_id == c.id)
        asistencias = reservas.filter(Reserva.estado == "ASISTIO").count()
        faltas = reservas.filter(Reserva.estado == "NO_ASISTIO").count()
        proxima = (
            reservas.filter(Reserva.estado == "CONFIRMADA", Reserva.fecha_inicio >= ahora)
            .order_by(Reserva.fecha_inicio)
            .first()
        )
        ultima = (
            db.query(func.max(Reserva.fecha_inicio))
            .filter(Reserva.cliente_id == c.id, Reserva.estado == "ASISTIO")
            .scalar()
        )
        filas.append({
            "id": c.id,
            "nombre": c.nombre,
            "telefono": c.telefono,
            "reservas": reservas.count(),
            "asistencias": asistencias,
            "faltas": faltas,
            "ultima_visita": a_chile(ultima).strftime("%d/%m/%Y") if ultima else None,
            "proxima": a_chile(proxima.fecha_inicio).strftime("%d/%m %H:%M") if proxima else None,
        })
    return filas
