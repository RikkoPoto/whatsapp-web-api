from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text

from app.database import Base


def ahora_utc():
    return datetime.now(timezone.utc)


class SesionChat(Base):
    __tablename__ = "sesiones_chat"

    id = Column(Integer, primary_key=True, index=True)
    telefono = Column(String(30), unique=True, index=True, nullable=False)
    nombre_cliente = Column(String(100), nullable=True)
    paso_actual = Column(String(50), default="INICIO", nullable=False)
    datos_temporales = Column(JSON, default=dict, nullable=False)
    ultima_interaccion = Column(DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc)


class Cliente(Base):
    __tablename__ = "clientes"

    id = Column(Integer, primary_key=True, index=True)
    wsp_id = Column(String(30), unique=True, index=True, nullable=False)
    nombre = Column(String(100), nullable=False)
    telefono = Column(String(20), nullable=False)
    creado_en = Column(DateTime(timezone=True), default=ahora_utc)
    actualizado_en = Column(DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc)


class Servicio(Base):
    __tablename__ = "servicios"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    descripcion = Column(String(255), nullable=True)
    duracion_minutos = Column(Integer, nullable=False)
    precio = Column(Integer, default=0, nullable=False)
    dias_permitidos = Column(String(20), nullable=True)
    orden = Column(Integer, default=0, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)


class Profesional(Base):
    __tablename__ = "profesionales"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    orden = Column(Integer, default=0, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)


class Reserva(Base):
    __tablename__ = "reservas"

    id = Column(Integer, primary_key=True, index=True)
    telefono_cliente = Column(String(30), index=True, nullable=False)
    nombre_cliente = Column(String(100), nullable=True)
    telefono_contacto = Column(String(20), nullable=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id"), nullable=False)
    servicio_id = Column(Integer, ForeignKey("servicios.id"), nullable=False)
    fecha_inicio = Column(DateTime(timezone=True), nullable=False)
    fecha_fin = Column(DateTime(timezone=True), nullable=False)
    estado = Column(String(20), default="CONFIRMADA", nullable=False)
    pago = Column(String(20), default="EN_LOCAL", nullable=False)
    creado_en = Column(DateTime(timezone=True), default=ahora_utc)


class MensajeLog(Base):
    __tablename__ = "mensajes_log"

    id = Column(Integer, primary_key=True, index=True)
    telefono = Column(String(30), index=True, nullable=False)
    direccion = Column(String(10), nullable=False)
    contenido = Column(Text, nullable=False)
    fecha = Column(DateTime(timezone=True), default=ahora_utc)
