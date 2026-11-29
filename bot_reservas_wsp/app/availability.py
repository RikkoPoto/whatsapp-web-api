from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import NEGOCIO
from app.models import Profesional, Reserva, Servicio

ZONA_CHILE = ZoneInfo("America/Santiago")
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def a_chile(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZONA_CHILE)


def etiqueta_dia(fecha: date) -> str:
    return f"{DIAS_SEMANA[fecha.weekday()]} {fecha.strftime('%d/%m')}"


def _dia_permitido(servicio: Servicio, fecha: date) -> bool:
    if not servicio.dias_permitidos:
        return True
    permitidos = {int(d) for d in servicio.dias_permitidos.split(",") if d.strip()}
    return fecha.weekday() in permitidos


def _jornada(fecha: date):
    horario = NEGOCIO["horario"].get(fecha.weekday())
    if not horario:
        return None
    apertura = time.fromisoformat(horario[0])
    cierre = time.fromisoformat(horario[1])
    return (
        datetime.combine(fecha, apertura, tzinfo=ZONA_CHILE),
        datetime.combine(fecha, cierre, tzinfo=ZONA_CHILE),
    )


def _profesionales(db: Session, profesional_id: Optional[int]) -> list:
    consulta = db.query(Profesional).filter(Profesional.activo == True)
    if profesional_id:
        consulta = consulta.filter(Profesional.id == profesional_id)
    return consulta.order_by(Profesional.orden, Profesional.id).all()


def horas_libres(db: Session, servicio: Servicio, fecha: date, profesional_id: Optional[int]) -> list:
    if not _dia_permitido(servicio, fecha):
        return []
    jornada = _jornada(fecha)
    if not jornada:
        return []

    inicio_jornada, fin_jornada = jornada
    profesionales = _profesionales(db, profesional_id)
    if not profesionales:
        return []

    reservas = db.query(Reserva).filter(
        Reserva.estado == "CONFIRMADA",
        Reserva.fecha_inicio < fin_jornada.astimezone(timezone.utc),
        Reserva.fecha_fin > inicio_jornada.astimezone(timezone.utc),
    ).all()
    ocupado = {}
    for r in reservas:
        ocupado.setdefault(r.profesional_id, []).append((a_chile(r.fecha_inicio), a_chile(r.fecha_fin)))

    limite = datetime.now(ZONA_CHILE) + timedelta(minutes=NEGOCIO["anticipacion_minutos"])
    duracion = timedelta(minutes=servicio.duracion_minutos)
    paso = timedelta(minutes=NEGOCIO["intervalo_minutos"])

    libres = []
    cursor = inicio_jornada
    while cursor + duracion <= fin_jornada:
        if cursor >= limite:
            fin = cursor + duracion
            for p in profesionales:
                choca = any(cursor < f and fin > i for i, f in ocupado.get(p.id, []))
                if not choca:
                    libres.append({"hora": cursor.strftime("%H:%M"), "profesional_id": p.id})
                    break
        cursor += paso
    return libres


def dias_disponibles(db: Session, servicio: Servicio, profesional_id: Optional[int]) -> list:
    hoy = datetime.now(ZONA_CHILE).date()
    dias = []
    for offset in range(NEGOCIO["dias_a_buscar"]):
        fecha = hoy + timedelta(days=offset)
        if horas_libres(db, servicio, fecha, profesional_id):
            dias.append(fecha)
        if len(dias) >= NEGOCIO["dias_a_mostrar"]:
            break
    return dias


def profesional_libre(db: Session, profesional_id: int, inicio: datetime, fin: datetime) -> bool:
    return not db.query(Reserva).filter(
        Reserva.estado == "CONFIRMADA",
        Reserva.profesional_id == profesional_id,
        Reserva.fecha_inicio < fin.astimezone(timezone.utc),
        Reserva.fecha_fin > inicio.astimezone(timezone.utc),
    ).first()
