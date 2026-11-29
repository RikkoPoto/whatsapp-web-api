from app.database import Base, SessionLocal, engine
from app.models import Profesional, Servicio

SERVICIOS = [
    {"nombre": "Corte de cabello", "duracion_minutos": 30, "precio": 23000, "orden": 1},
    {
        "nombre": "Corte de cabello y barba",
        "descripcion": "Asesoría para el cliente. Termina con lavado, secado y aplicación de productos.",
        "duracion_minutos": 60,
        "precio": 32000,
        "orden": 2,
    },
    {"nombre": "Arreglo de barba", "duracion_minutos": 30, "precio": 18000, "orden": 3},
    {"nombre": "Corte niño (hasta 12 años)", "duracion_minutos": 30, "precio": 19000, "orden": 4},
    {"nombre": "Cobs Rugby (lunes a miércoles)", "duracion_minutos": 30, "precio": 20000, "dias_permitidos": "0,1,2", "orden": 5},
    {"nombre": "Socio The Lodge", "duracion_minutos": 30, "precio": 68000, "orden": 6, "activo": False},
    {"nombre": "Mensualidad Golden (8 sesiones)", "duracion_minutos": 30, "precio": 110000, "orden": 7, "activo": False},
    {"nombre": "Domicilio Juan Pablo", "duracion_minutos": 60, "precio": 70000, "orden": 8, "activo": False},
    {"nombre": "Evento empresa + IVA (desde)", "duracion_minutos": 180, "precio": 350000, "orden": 9, "activo": False},
]

PROFESIONALES = [
    {"nombre": "Juan Pablo", "orden": 1},
    {"nombre": "Andrés", "orden": 2},
]


def cargar_datos():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Servicio).count() == 0:
            db.add_all(Servicio(**s) for s in SERVICIOS)
        if db.query(Profesional).count() == 0:
            db.add_all(Profesional(**p) for p in PROFESIONALES)
        db.commit()
        print("Servicios y profesionales de The Lodge cargados en agenda.db")
    except Exception as e:
        db.rollback()
        print(f"Error al cargar datos: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    cargar_datos()
