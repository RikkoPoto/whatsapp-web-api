import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.availability import (
    ZONA_CHILE,
    a_chile,
    dias_disponibles,
    etiqueta_dia,
    horas_libres,
    profesional_libre,
)
from app.config import NEGOCIO
from app.models import Cliente, Profesional, Reserva, Servicio, SesionChat
from app.whatsapp_client import enviar_texto

EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
PIE_VOLVER = "Escribe el número, o *volver* para regresar."
MAX_HORAS_SIN_TURNO = 10
HORA_CORTE_TARDE = "13:00"
FORMATO_DATOS = "*Nombre Apellido / número*"
EJEMPLO_DATOS = "_Juan Pérez / 9 1234 5678_"
SALUDOS = {"hola", "holi", "buenas", "buenos dias", "buenas tardes", "buenas noches", "menu", "inicio", "ola"}


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    return " ".join(sin_tildes.replace("*", "").split()).strip(" .!?¿¡")


def precio(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


def primer_nombre(nombre: Optional[str]) -> str:
    return nombre.split()[0] if nombre else ""


def normalizar_telefono(texto: str) -> Optional[str]:
    digitos = "".join(c for c in texto if c.isdigit())
    if len(digitos) == 9 and digitos.startswith("9"):
        return "56" + digitos
    if len(digitos) == 11 and digitos.startswith("569"):
        return digitos
    if texto.strip().startswith("+") and 10 <= len(digitos) <= 15 and not digitos.startswith("56"):
        return digitos
    return None


def formatear_telefono(telefono: str) -> str:
    if len(telefono) == 11 and telefono.startswith("569"):
        return f"+56 9 {telefono[3:7]} {telefono[7:]}"
    return f"+{telefono}"


def obtener_cliente(db: Session, wsp_id: str) -> Optional[Cliente]:
    return db.query(Cliente).filter(Cliente.wsp_id == wsp_id).first()


def guardar(sesion: SesionChat, **valores):
    datos = dict(sesion.datos_temporales or {})
    datos.update(valores)
    sesion.datos_temporales = datos


def dato(sesion: SesionChat, clave: str):
    return (sesion.datos_temporales or {}).get(clave)


def obtener_sesion(db: Session, telefono: str) -> SesionChat:
    sesion = db.query(SesionChat).filter(SesionChat.telefono == telefono).first()
    if not sesion:
        sesion = SesionChat(telefono=telefono, paso_actual="INICIO", datos_temporales={})
        db.add(sesion)
        db.commit()
        db.refresh(sesion)
        return sesion

    ultima = sesion.ultima_interaccion
    if ultima is not None:
        if ultima.tzinfo is None:
            ultima = ultima.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - ultima > timedelta(minutes=NEGOCIO["expiracion_sesion_minutos"]):
            sesion.paso_actual = "INICIO"
            sesion.datos_temporales = {}
            db.commit()
    return sesion


async def ofrecer(db: Session, sesion: SesionChat, paso: str, encabezado: str, opciones: list, pie: str = PIE_VOLVER):
    lineas = []
    numeros = {}
    alias = {}
    for i, (clave, etiqueta, nombre_alias) in enumerate(opciones):
        icono = EMOJIS[i] if i < len(EMOJIS) else f"*{i + 1}.*"
        lineas.append(f"{icono} {etiqueta}")
        numeros[str(i + 1)] = clave
        if nombre_alias:
            alias[normalizar(nombre_alias)] = clave

    guardar(sesion, opciones=numeros, alias=alias)
    sesion.paso_actual = paso
    db.commit()
    await enviar_texto(sesion.telefono, f"{encabezado}\n\n" + "\n".join(lineas) + f"\n\n{pie}")


def elegir(sesion: SesionChat, entrada: str) -> Optional[str]:
    texto = normalizar(entrada)
    numeros = dato(sesion, "opciones") or {}
    alias = dato(sesion, "alias") or {}
    if texto in numeros:
        return numeros[texto]
    if texto in alias:
        return alias[texto]
    if len(texto) >= 3:
        candidatos = {v for k, v in alias.items() if texto in k}
        if len(candidatos) == 1:
            return candidatos.pop()
    return None


async def no_entendi(sesion: SesionChat):
    await enviar_texto(
        sesion.telefono,
        "No entendí tu respuesta 🤔\nEscribe el número de una opción, o *volver* para regresar.",
    )


async def mostrar_menu(db: Session, sesion: SesionChat):
    sesion.datos_temporales = {}
    cliente = obtener_cliente(db, sesion.telefono)
    nombre = primer_nombre(cliente.nombre if cliente else sesion.nombre_cliente)
    saludo = (
        f"👋 ¡Hola {nombre}! Bienvenido a *{NEGOCIO['nombre']}* 💈"
        if nombre
        else f"👋 ¡Hola! Bienvenido a *{NEGOCIO['nombre']}* 💈"
    )

    activas = proximas_reservas(db, sesion.telefono)
    bloque_reservas = ""
    if activas:
        detalle = "\n".join(f"• {describir_reserva(db, r)}" for r in activas)
        titulo_cita = "📌 *Ya tienes una hora agendada:*" if len(activas) == 1 else "📌 *Ya tienes horas agendadas:*"
        bloque_reservas = f"\n\n{titulo_cita}\n{detalle}"

    encabezado = (
        f"{saludo}\n\n"
        f"📋 _Aviso de privacidad_: tu nombre y teléfono se usan solo para gestionar tus reservas en {NEGOCIO['nombre']}."
        f"{bloque_reservas}\n\n"
        "¿Qué quieres hacer?"
    )
    opciones = [
        ("M_AGENDAR", "Agendar una hora", "agendar"),
        ("M_CANCELAR", "Cancelar una hora", "cancelar hora"),
        ("M_SALIR", "Salir", "salir"),
    ]
    await ofrecer(db, sesion, "MENU", encabezado, opciones, "Escribe el número de tu opción.")


async def salir(db: Session, sesion: SesionChat):
    sesion.paso_actual = "INICIO"
    sesion.datos_temporales = {}
    db.commit()
    await enviar_texto(
        sesion.telefono,
        f"👋 ¡Gracias por escribir a {NEGOCIO['nombre']}! Cuando quieras agendar, escribe *hola*.",
    )


async def procesar_menu(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    texto = normalizar(entrada)
    if clave == "M_AGENDAR" or "agend" in texto or "reserv" in texto:
        await mostrar_servicios(db, sesion)
    elif clave == "M_CANCELAR" or "cancel" in texto or "anul" in texto:
        await mostrar_cancelar(db, sesion)
    elif clave == "M_SALIR":
        await salir(db, sesion)
    else:
        await enviar_texto(sesion.telefono, "Escribe *1* para agendar, *2* para cancelar una hora o *3* para salir.")


def servicios_activos(db: Session) -> list:
    return db.query(Servicio).filter(Servicio.activo == True).order_by(Servicio.orden, Servicio.id).all()


def profesionales_activos(db: Session) -> list:
    return db.query(Profesional).filter(Profesional.activo == True).order_by(Profesional.orden, Profesional.id).all()


async def mostrar_servicios(db: Session, sesion: SesionChat):
    servicios = servicios_activos(db)
    if not servicios:
        await enviar_texto(sesion.telefono, "Por ahora no hay servicios disponibles para agendar.")
        await mostrar_menu(db, sesion)
        return
    opciones = [
        (f"S{s.id}", f"{s.nombre} ({s.duracion_minutos} min — {precio(s.precio)})", s.nombre)
        for s in servicios
    ]
    await ofrecer(
        db,
        sesion,
        "SERVICIO",
        "✂️ *¿Qué servicio deseas agendar?*",
        opciones,
        "Escribe el número o nombre del servicio, o *volver* para regresar.",
    )


async def procesar_servicio(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    guardar(sesion, servicio_id=int(clave[1:]))
    await mostrar_profesionales(db, sesion)


async def mostrar_profesionales(db: Session, sesion: SesionChat):
    profesionales = profesionales_activos(db)
    if len(profesionales) <= 1:
        guardar(sesion, profesional_id=profesionales[0].id if profesionales else None, salto_profesional=True)
        await mostrar_dias(db, sesion)
        return
    guardar(sesion, salto_profesional=False)
    opciones = [(f"P{p.id}", p.nombre, p.nombre) for p in profesionales]
    opciones.append(("P0", "Me da lo mismo", "lo mismo"))
    await ofrecer(db, sesion, "PROFESIONAL", "💈 *¿Con quién te quieres atender?*", opciones)


async def procesar_profesional(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    profesional_id = int(clave[1:])
    guardar(sesion, profesional_id=profesional_id or None)
    await mostrar_dias(db, sesion)


async def mostrar_dias(db: Session, sesion: SesionChat):
    servicio = db.get(Servicio, dato(sesion, "servicio_id"))
    dias = dias_disponibles(db, servicio, dato(sesion, "profesional_id"))
    if not dias:
        guardar(sesion, opciones={}, alias={})
        sesion.paso_actual = "DIA"
        db.commit()
        await enviar_texto(
            sesion.telefono,
            "😕 No quedan horas disponibles en las próximas semanas para esa opción.\nEscribe *volver* para elegir otra.",
        )
        return
    opciones = [(f"D{d.isoformat()}", etiqueta_dia(d), etiqueta_dia(d)) for d in dias]
    await ofrecer(db, sesion, "DIA", "📅 *¿Qué día prefieres?*", opciones)


async def procesar_dia(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    guardar(sesion, fecha=clave[1:], turno=None)
    await mostrar_horas(db, sesion)


def _libres_del_dia(db: Session, sesion: SesionChat) -> list:
    servicio = db.get(Servicio, dato(sesion, "servicio_id"))
    fecha = date.fromisoformat(dato(sesion, "fecha"))
    return horas_libres(db, servicio, fecha, dato(sesion, "profesional_id"))


def _filtrar_turno(libres: list, turno: Optional[str]) -> list:
    if turno == "M":
        return [h for h in libres if h["hora"] < HORA_CORTE_TARDE]
    if turno == "T":
        return [h for h in libres if h["hora"] >= HORA_CORTE_TARDE]
    return libres


async def mostrar_turnos(db: Session, sesion: SesionChat, libres: list):
    fecha = date.fromisoformat(dato(sesion, "fecha"))
    opciones = []
    manana = _filtrar_turno(libres, "M")
    tarde = _filtrar_turno(libres, "T")
    if manana:
        opciones.append(("T_M", f"Mañana ({manana[0]['hora']} a {manana[-1]['hora']})", "manana"))
    if tarde:
        opciones.append(("T_T", f"Tarde ({tarde[0]['hora']} a {tarde[-1]['hora']})", "tarde"))
    guardar(sesion, turno=None)
    await ofrecer(db, sesion, "TURNO", f"🕒 *¿En qué horario el {etiqueta_dia(fecha)}?*", opciones)


async def procesar_turno(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    guardar(sesion, turno=clave[2:])
    await mostrar_horas(db, sesion)


async def mostrar_horas(db: Session, sesion: SesionChat):
    fecha = date.fromisoformat(dato(sesion, "fecha"))
    libres = _libres_del_dia(db, sesion)
    if not libres:
        await enviar_texto(sesion.telefono, "😕 Ese día ya no tiene horas libres. Elige otro, por favor.")
        await mostrar_dias(db, sesion)
        return

    turno = dato(sesion, "turno")
    if not turno and len(libres) > MAX_HORAS_SIN_TURNO:
        await mostrar_turnos(db, sesion, libres)
        return

    filtradas = _filtrar_turno(libres, turno)
    if not filtradas:
        await mostrar_turnos(db, sesion, libres)
        return

    opciones = [(f"H{h['hora']}|{h['profesional_id']}", h["hora"], h["hora"]) for h in filtradas]
    await ofrecer(db, sesion, "HORA", f"🕒 *Horas disponibles el {etiqueta_dia(fecha)}:*", opciones)


async def procesar_hora(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    hora, profesional_id = clave[1:].split("|")
    guardar(sesion, hora=hora, profesional_asignado=int(profesional_id))
    if obtener_cliente(db, sesion.telefono):
        await mostrar_confirmacion(db, sesion)
    else:
        await pedir_datos(db, sesion, primera_vez=True)


async def pedir_datos(db: Session, sesion: SesionChat, primera_vez: bool = False):
    sesion.paso_actual = "DATOS"
    db.commit()
    intro = "📝 Para registrar tu reserva necesito tus datos." if primera_vez else "📝 Escribe tus datos nuevos."
    await enviar_texto(
        sesion.telefono,
        f"{intro} Escríbelos en *un solo mensaje*, así:\n\n"
        f"{FORMATO_DATOS}\n\n"
        f"Ejemplo: {EJEMPLO_DATOS}",
    )


def separar_datos(entrada: str):
    texto = " ".join(entrada.replace("\n", " / ").split())
    if "/" in texto:
        nombre, telefono = texto.split("/", 1)
    else:
        coincidencia = re.search(r"(\+?\d[\d\s\-.]{7,})$", texto)
        if not coincidencia:
            return texto, ""
        nombre, telefono = texto[: coincidencia.start()], coincidencia.group(1)
    nombre = nombre.strip(" ,;-/").strip()
    telefono = telefono.replace("/", " ").strip(" ,;-")
    return nombre, telefono


async def procesar_datos(db: Session, sesion: SesionChat, entrada: str):
    nombre, telefono_texto = separar_datos(entrada)
    telefono = normalizar_telefono(telefono_texto) if telefono_texto else None
    nombre_valido = len(nombre.split()) >= 2 and not any(c.isdigit() for c in nombre)

    if not telefono_texto:
        problema = "Me faltó tu número de teléfono 📱"
    elif not telefono:
        problema = "Ese número no parece válido 🤔"
    elif not nombre_valido:
        problema = "Me faltó tu nombre *y apellido* 👤"
    else:
        await registrar_cliente(db, sesion, nombre.title(), telefono)
        return

    await enviar_texto(
        sesion.telefono,
        f"{problema}\nEscríbelo todo en un mensaje, así:\n\n{FORMATO_DATOS}\n\nEjemplo: {EJEMPLO_DATOS}",
    )


async def registrar_cliente(db: Session, sesion: SesionChat, nombre: str, telefono: str):
    cliente = obtener_cliente(db, sesion.telefono)
    if cliente:
        cliente.nombre = nombre
        cliente.telefono = telefono
    else:
        db.add(Cliente(wsp_id=sesion.telefono, nombre=nombre, telefono=telefono))
    sesion.nombre_cliente = nombre
    db.commit()
    await mostrar_confirmacion(db, sesion)


async def mostrar_confirmacion(db: Session, sesion: SesionChat):
    servicio = db.get(Servicio, dato(sesion, "servicio_id"))
    profesional = db.get(Profesional, dato(sesion, "profesional_asignado"))
    cliente = obtener_cliente(db, sesion.telefono)
    fecha = date.fromisoformat(dato(sesion, "fecha"))
    encabezado = (
        f"✅ Horario seleccionado: *{etiqueta_dia(fecha)} {dato(sesion, 'hora')}*\n"
        f"✂️ {servicio.nombre} — {precio(servicio.precio)}\n"
        f"💈 Con {profesional.nombre}\n"
        f"👤 {cliente.nombre}\n"
        f"📱 {formatear_telefono(cliente.telefono)}\n\n"
        "¿Confirmas la reserva?"
    )
    opciones = [
        ("C_SI", "Sí, confirmar", "si"),
        ("C_NO", "No, elegir otra hora", "no"),
        ("C_DATOS", "Cambiar mis datos", "cambiar mis datos"),
    ]
    await ofrecer(db, sesion, "CONFIRMAR", encabezado, opciones)


async def procesar_confirmacion(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if clave == "C_NO":
        await mostrar_horas(db, sesion)
    elif clave == "C_SI":
        await crear_reserva(db, sesion)
    elif clave == "C_DATOS":
        await pedir_datos(db, sesion)
    else:
        await no_entendi(sesion)


async def crear_reserva(db: Session, sesion: SesionChat):
    servicio = db.get(Servicio, dato(sesion, "servicio_id"))
    profesional = db.get(Profesional, dato(sesion, "profesional_asignado"))
    fecha = date.fromisoformat(dato(sesion, "fecha"))
    inicio = datetime.combine(fecha, datetime.strptime(dato(sesion, "hora"), "%H:%M").time(), tzinfo=ZONA_CHILE)
    fin = inicio + timedelta(minutes=servicio.duracion_minutos)

    if not profesional_libre(db, profesional.id, inicio, fin):
        await enviar_texto(sesion.telefono, "😕 Alguien acaba de tomar esa hora. Elige otra, por favor.")
        await mostrar_horas(db, sesion)
        return

    cliente = obtener_cliente(db, sesion.telefono)
    reserva = Reserva(
        telefono_cliente=sesion.telefono,
        nombre_cliente=cliente.nombre,
        telefono_contacto=cliente.telefono,
        cliente_id=cliente.id,
        profesional_id=profesional.id,
        servicio_id=servicio.id,
        fecha_inicio=inicio.astimezone(timezone.utc),
        fecha_fin=fin.astimezone(timezone.utc),
        estado="CONFIRMADA",
        pago="EN_LOCAL",
    )
    db.add(reserva)
    sesion.paso_actual = "INICIO"
    sesion.datos_temporales = {}
    db.commit()
    db.refresh(reserva)

    await enviar_texto(
        sesion.telefono,
        f"✅ *¡Reserva N° {reserva.id} confirmada!*\n"
        f"📅 {etiqueta_dia(fecha)} a las {inicio.strftime('%H:%M')}\n"
        f"✂️ {servicio.nombre} con {profesional.nombre}\n"
        f"💵 Pagas en el local: {precio(servicio.precio)}\n"
        f"📍 {NEGOCIO['direccion']}\n\n"
        "¡Te esperamos! Si necesitas anularla, escribe *cancelar hora*.",
    )


def proximas_reservas(db: Session, telefono: str) -> list:
    return (
        db.query(Reserva)
        .filter(
            Reserva.telefono_cliente == telefono,
            Reserva.estado == "CONFIRMADA",
            Reserva.fecha_inicio >= datetime.now(timezone.utc),
        )
        .order_by(Reserva.fecha_inicio)
        .all()
    )


def describir_reserva(db: Session, reserva: Reserva) -> str:
    inicio = a_chile(reserva.fecha_inicio)
    servicio = db.get(Servicio, reserva.servicio_id)
    profesional = db.get(Profesional, reserva.profesional_id)
    return f"{etiqueta_dia(inicio.date())} {inicio.strftime('%H:%M')} — {servicio.nombre} con {profesional.nombre}"


async def mostrar_cancelar(db: Session, sesion: SesionChat):
    reservas = proximas_reservas(db, sesion.telefono)
    if not reservas:
        await enviar_texto(sesion.telefono, "No tienes horas agendadas por ahora.")
        await mostrar_menu(db, sesion)
        return
    opciones = [(f"R{r.id}", describir_reserva(db, r), None) for r in reservas]
    await ofrecer(db, sesion, "CANCELAR", "🗓️ *Tus próximas horas:*\n¿Cuál quieres cancelar?", opciones)


async def procesar_cancelar(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if not clave:
        await no_entendi(sesion)
        return
    reserva = db.get(Reserva, int(clave[1:]))
    guardar(sesion, reserva_id=reserva.id)
    inicio = a_chile(reserva.fecha_inicio)
    opciones = [("X_SI", "Sí, cancelar", "si"), ("X_NO", "No, mantenerla", "no")]
    await ofrecer(
        db,
        sesion,
        "CONFIRMAR_CANCELACION",
        f"¿Seguro que quieres cancelar tu hora del *{etiqueta_dia(inicio.date())} a las {inicio.strftime('%H:%M')}*?",
        opciones,
    )


async def procesar_confirmar_cancelacion(db: Session, sesion: SesionChat, entrada: str):
    clave = elegir(sesion, entrada)
    if clave not in {"X_SI", "X_NO"}:
        await no_entendi(sesion)
        return
    if clave == "X_SI":
        reserva = db.get(Reserva, dato(sesion, "reserva_id"))
        if reserva and reserva.telefono_cliente == sesion.telefono:
            reserva.estado = "CANCELADA"
        mensaje = "✅ Tu hora fue cancelada. Escribe *agendar* si quieres reservar otra."
    else:
        mensaje = "👍 Perfecto, tu hora se mantiene."
    sesion.paso_actual = "INICIO"
    sesion.datos_temporales = {}
    db.commit()
    await enviar_texto(sesion.telefono, mensaje)


async def volver(db: Session, sesion: SesionChat):
    paso = sesion.paso_actual
    if paso == "PROFESIONAL":
        await mostrar_servicios(db, sesion)
    elif paso == "DIA":
        if dato(sesion, "salto_profesional"):
            await mostrar_servicios(db, sesion)
        else:
            await mostrar_profesionales(db, sesion)
    elif paso == "TURNO":
        await mostrar_dias(db, sesion)
    elif paso == "HORA":
        if dato(sesion, "turno"):
            await mostrar_turnos(db, sesion, _libres_del_dia(db, sesion))
        else:
            await mostrar_dias(db, sesion)
    elif paso == "DATOS":
        if obtener_cliente(db, sesion.telefono):
            await mostrar_confirmacion(db, sesion)
        else:
            await mostrar_horas(db, sesion)
    elif paso == "CONFIRMAR":
        await mostrar_horas(db, sesion)
    elif paso == "CONFIRMAR_CANCELACION":
        await mostrar_cancelar(db, sesion)
    else:
        await mostrar_menu(db, sesion)


PROCESADORES = {
    "MENU": procesar_menu,
    "SERVICIO": procesar_servicio,
    "PROFESIONAL": procesar_profesional,
    "DIA": procesar_dia,
    "TURNO": procesar_turno,
    "HORA": procesar_hora,
    "DATOS": procesar_datos,
    "CONFIRMAR": procesar_confirmacion,
    "CANCELAR": procesar_cancelar,
    "CONFIRMAR_CANCELACION": procesar_confirmar_cancelacion,
}


async def procesar_mensaje(db: Session, telefono: str, entrada: str, nombre_wsp: Optional[str] = None):
    entrada = entrada.strip()
    if not entrada:
        return

    sesion = obtener_sesion(db, telefono)
    if not sesion.nombre_cliente and nombre_wsp:
        sesion.nombre_cliente = nombre_wsp.strip()[:90]
        db.commit()

    texto = normalizar(entrada)
    paso = sesion.paso_actual

    if texto == "salir":
        await salir(db, sesion)
        return
    if texto in {"volver", "atras"}:
        await volver(db, sesion)
        return
    if paso != "CONFIRMAR_CANCELACION" and texto in {"cancelar hora", "cancelar", "anular", "anular hora"}:
        await mostrar_cancelar(db, sesion)
        return
    if paso not in {"SERVICIO", "DATOS"} and texto in {"agendar", "reservar", "agendar hora"}:
        await mostrar_servicios(db, sesion)
        return
    if texto in SALUDOS or paso == "INICIO":
        await mostrar_menu(db, sesion)
        return

    procesador = PROCESADORES.get(paso)
    if procesador:
        await procesador(db, sesion, entrada)
    else:
        await mostrar_menu(db, sesion)
