from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session
from app.models import Reserva, Puesto

ZONA_CHILE = ZoneInfo("America/Santiago")
HORA_APERTURA = time(10, 0)
HORA_CIERRE = time(19, 0)
INTERVALO_MINUTOS = 30

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

def _a_chile(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZONA_CHILE)

def obtener_proximos_dias(cantidad: int = 5) -> list[dict]:
    ahora = datetime.now(ZONA_CHILE).date()
    dias = []
    offset = 0
    while len(dias) < cantidad:
        fecha = ahora + timedelta(days=offset)
        offset += 1
        if fecha.weekday() == 6:
            continue
        etiqueta = f"{DIAS_SEMANA[fecha.weekday()]} {fecha.strftime('%d/%m')}"
        dias.append({
            "id": f"DIA_{fecha.isoformat()}",
            "title": etiqueta[:24],
            "description": "Ver horarios disponibles"
        })
    return dias

def obtener_bloques_libres(db: Session, fecha_str: str, duracion_min: int) -> list[dict]:
    fecha_obj = datetime.strptime(fecha_str, "%Y-%m-%d").date()
    ahora_chile = datetime.now(ZONA_CHILE)

    puestos_activos = db.query(Puesto).filter(Puesto.activo == True).all()
    if not puestos_activos:
        return []

    inicio_jornada = datetime.combine(fecha_obj, HORA_APERTURA, tzinfo=ZONA_CHILE)
    fin_jornada = datetime.combine(fecha_obj, HORA_CIERRE, tzinfo=ZONA_CHILE)

    reservas_dia = db.query(Reserva).filter(
        Reserva.estado == "CONFIRMADA",
        Reserva.fecha_inicio >= inicio_jornada.astimezone(timezone.utc),
        Reserva.fecha_fin <= fin_jornada.astimezone(timezone.utc)
    ).all()

    bloques_disponibles = []
    cursor = inicio_jornada

    while cursor + timedelta(minutes=duracion_min) <= fin_jornada:
        fin_propuesto = cursor + timedelta(minutes=duracion_min)

        if cursor > ahora_chile + timedelta(minutes=15):
            puesto_libre = None
            for puesto in puestos_activos:
                choca = any(
                    r.puesto_id == puesto.id and
                    not (fin_propuesto <= _a_chile(r.fecha_inicio) or
                         cursor >= _a_chile(r.fecha_fin))
                    for r in reservas_dia
                )
                if not choca:
                    puesto_libre = puesto
                    break

            if puesto_libre:
                hora_txt = cursor.strftime("%H:%M")
                bloques_disponibles.append({
                    "id": f"HORA_{hora_txt}_{puesto_libre.id}",
                    "title": f"{hora_txt} hrs",
                    "description": f"Atiende: {puesto_libre.nombre}"[:72]
                })

        cursor += timedelta(minutes=INTERVALO_MINUTOS)
        if len(bloques_disponibles) >= 10:
            break

    return bloques_disponibles