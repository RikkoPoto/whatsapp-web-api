from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, Boolean, JSON, Text, ForeignKey
from app.database import Base

class SesionChat(Base):
    __tablename__ = "sesiones_chat"

    id = Column(Integer, primary_key=True, index=True)
    telefono = Column(String(30), unique=True, index=True, nullable=False)
    nombre_cliente = Column(String(100), nullable=True)
    paso_actual = Column(String(50), default="INICIO", nullable=False)
    datos_temporales = Column(JSON, default=dict, nullable=False)
    ultima_interaccion = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

class Servicio(Base):
    __tablename__ = "servicios"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    duracion_minutos = Column(Integer, nullable=False)
    precio = Column(Integer, default=0, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)

class Puesto(Base):
    __tablename__ = "puestos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    activo = Column(Boolean, default=True, nullable=False)

class Reserva(Base):
    __tablename__ = "reservas"

    id = Column(Integer, primary_key=True, index=True)
    telefono_cliente = Column(String(30), index=True, nullable=False)
    nombre_cliente = Column(String(100), nullable=True)
    puesto_id = Column(Integer, ForeignKey("puestos.id"), nullable=False)
    servicio_id = Column(Integer, ForeignKey("servicios.id"), nullable=False)
    fecha_inicio = Column(DateTime(timezone=True), nullable=False)
    fecha_fin = Column(DateTime(timezone=True), nullable=False)
    estado = Column(String(20), default="CONFIRMADA", nullable=False)
    creado_en = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class MensajeLog(Base):
    __tablename__ = "mensajes_log"

    id = Column(Integer, primary_key=True, index=True)
    telefono = Column(String(30), index=True, nullable=False)
    direccion = Column(String(10), nullable=False)  # ENTRANTE / SALIENTE
    contenido = Column(Text, nullable=False)
    fecha = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))