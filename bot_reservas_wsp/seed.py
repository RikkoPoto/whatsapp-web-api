from app.database import engine, Base, SessionLocal
from app.models import Puesto, Servicio

def cargar_datos_prueba():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        if db.query(Puesto).count() == 0:
            puestos = [
                Puesto(nombre="Sillón 1 - Barbero", activo=True),
                Puesto(nombre="Sillón 2 - Estilista", activo=True),
            ]
            db.add_all(puestos)

        if db.query(Servicio).count() == 0:
            servicios = [
                Servicio(nombre="Corte de pelo", duracion_minutos=30, precio=12000, activo=True),
                Servicio(nombre="Corte + Barba", duracion_minutos=60, precio=18000, activo=True),
                Servicio(nombre="Perfilado de barba", duracion_minutos=20, precio=8000, activo=True),
            ]
            db.add_all(servicios)

        db.commit()
        print("Datos de prueba insertados correctamente en agenda.db")
    except Exception as e:
        db.rollback()
        print(f"Error al insertar datos: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    cargar_datos_prueba()