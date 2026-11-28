from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from app.models import SesionChat, Servicio, Reserva, Puesto
from app.availability import obtener_proximos_dias, obtener_bloques_libres, ZONA_CHILE, _a_chile
from app.whatsapp_client import enviar_texto, enviar_botones, enviar_lista

def obtener_sesion(db: Session, telefono: str) -> SesionChat:
    sesion = db.query(SesionChat).filter(SesionChat.telefono == telefono).first()
    ahora = datetime.now(timezone.utc)
    if not sesion:
        sesion = SesionChat(telefono=telefono, paso_actual="INICIO", datos_temporales={})
        db.add(sesion)
        db.commit()
        db.refresh(sesion)
    elif sesion.ultima_interaccion:
        ultima = sesion.ultima_interaccion
        if ultima.tzinfo is None:
            ultima = ultima.replace(tzinfo=timezone.utc)
        if (ahora - ultima) > timedelta(minutes=15):
            sesion.paso_actual = "INICIO"
            sesion.datos_temporales = {}
            db.commit()
    return sesion

async def mostrar_menu_principal(db: Session, sesion: SesionChat):
    sesion.paso_actual = "MENU_PRINCIPAL"
    sesion.datos_temporales = {}
    db.commit()
    saludo = f"👋 ¡Hola {sesion.nombre_cliente}! Bienvenido/a." if sesion.nombre_cliente else "👋 ¡Hola! Bienvenido/a."
    await enviar_botones(
        sesion.telefono,
        f"{saludo}\n\n¿Qué quieres hacer?",
        [
            {"id": "ACCION_AGENDAR", "title": "Agendar una hora"},
            {"id": "ACCION_VER", "title": "Ver o cancelar mi próxima hora"},
            {"id": "ACCION_SALIR", "title": "Salir"}
        ],
        allow_back=False
    )

async def procesar_mensaje(db: Session, telefono: str, entrada: str):
    entrada = entrada.strip()
    sesion = obtener_sesion(db, telefono)

    if entrada.lower() in {"hola", "menu", "inicio", "volver"}:
        await mostrar_menu_principal(db, sesion)
        return

    if entrada.lower() in {"salir", "ACCION_SALIR"}:
        sesion.paso_actual = "INICIO"
        sesion.datos_temporales = {}
        db.commit()
        await enviar_texto(telefono, "👋 ¡Hasta luego! Escribe *hola* cuando necesites agendar nuevamente.")
        return

    if sesion.paso_actual == "INICIO":
        await mostrar_menu_principal(db, sesion)
        return

    if sesion.paso_actual == "MENU_PRINCIPAL":
        if entrada == "ACCION_AGENDAR" or entrada.lower() == "agendar":
            servicios = db.query(Servicio).filter(Servicio.activo == True).all()
            if not servicios:
                await enviar_texto(telefono, "No hay servicios disponibles por el momento.")
                return

            filas = [
                {
                    "id": f"SERV_{s.id}",
                    "title": s.nombre,
                    "description": f"{s.duracion_minutos} min — ${s.precio:,}"
                }
                for s in servicios
            ]
            sesion.paso_actual = "ELIGIENDO_SERVICIO"
            db.commit()
            await enviar_lista(telefono, "📋 *¿Qué servicio deseas agendar?*", "Ver servicios", "Servicios", filas, allow_back=True)

        elif entrada == "ACCION_VER" or "cancelar" in entrada.lower():
            ahora_utc = datetime.now(timezone.utc)
            reservas = db.query(Reserva).filter(
                Reserva.telefono_cliente == telefono,
                Reserva.estado == "CONFIRMADA",
                Reserva.fecha_inicio >= ahora_utc
            ).order_by(Reserva.fecha_inicio.asc()).all()

            if not reservas:
                await enviar_texto(telefono, "No tienes reservas próximas registradas.")
                await mostrar_menu_principal(db, sesion)
                return

            filas_cancelar = []
            for r in reservas:
                fecha_local = _a_chile(r.fecha_inicio)
                serv = db.query(Servicio).filter(Servicio.id == r.servicio_id).first()
                nombre_serv = serv.nombre if serv else "Servicio"
                filas_cancelar.append({
                    "id": f"CANCELAR_{r.id}",
                    "title": f"Cancelar {nombre_serv}",
                    "description": fecha_local.strftime("%d/%m a las %H:%M hrs")
                })

            sesion.paso_actual = "GESTIONANDO_RESERVAS"
            db.commit()
            await enviar_lista(
                telefono,
                "🗓️ *Tus reservas activas:*\nSi necesitas anular alguna, elige su número:",
                "Opciones",
                "Anular reserva",
                filas_cancelar,
                allow_back=True
            )
        else:
            await mostrar_menu_principal(db, sesion)
        return

    if sesion.paso_actual == "GESTIONANDO_RESERVAS":
        if entrada.startswith("CANCELAR_"):
            reserva_id = int(entrada.split("_")[1])
            reserva = db.query(Reserva).filter(
                Reserva.id == reserva_id,
                Reserva.telefono_cliente == telefono
            ).first()
            if reserva:
                reserva.estado = "CANCELADA"
                db.commit()
                await enviar_texto(telefono, "✅ Tu reserva fue cancelada y el horario quedó liberado.")
        await mostrar_menu_principal(db, sesion)
        return

    if sesion.paso_actual == "ELIGIENDO_SERVICIO":
        if not entrada.startswith("SERV_"):
            await enviar_texto(telefono, "Por favor, escribe el número del servicio o *volver* para regresar.")
            return

        servicio_id = int(entrada.split("_")[1])
        servicio = db.query(Servicio).filter(Servicio.id == servicio_id).first()
        if not servicio:
            await mostrar_menu_principal(db, sesion)
            return

        sesion.datos_temporales = {
            "servicio_id": servicio.id,
            "servicio_nombre": servicio.nombre,
            "duracion": servicio.duracion_minutos
        }
        sesion.paso_actual = "ELIGIENDO_DIA"
        db.commit()

        dias = obtener_proximos_dias(5)
        await enviar_lista(telefono, "📅 *¿Qué día prefieres?*", "Elegir día", "Días disponibles", dias, allow_back=True)
        return

    if sesion.paso_actual == "ELIGIENDO_DIA":
        if not entrada.startswith("DIA_"):
            await enviar_texto(telefono, "Escribe el número del día o *volver* para regresar.")
            return

        fecha_str = entrada.split("_")[1]
        duracion = sesion.datos_temporales["duracion"]
        bloques = obtener_bloques_libres(db, fecha_str, duracion)

        if not bloques:
            await enviar_texto(telefono, "No quedan horas disponibles para ese día. Elige otro número o escribe *volver*.")
            return

        fecha_dt = datetime.strptime(fecha_str, "%Y-%m-%d")
        datos = dict(sesion.datos_temporales)
        datos["fecha"] = fecha_str
        sesion.datos_temporales = datos
        sesion.paso_actual = "ELIGIENDO_HORA"
        db.commit()

        await enviar_lista(
            telefono,
            f"🕒 *Horas disponibles el {fecha_dt.strftime('%d/%m')}:*",
            "Ver horas",
            "Horarios libres",
            bloques,
            allow_back=True
        )
        return

    if sesion.paso_actual == "ELIGIENDO_HORA":
        if not entrada.startswith("HORA_"):
            await enviar_texto(telefono, "Escribe el número del horario o *volver* para regresar.")
            return

        _, hora_str, puesto_id_str = entrada.split("_")
        datos = dict(sesion.datos_temporales)
        datos["hora"] = hora_str
        datos["puesto_id"] = int(puesto_id_str)
        sesion.datos_temporales = datos

        if not sesion.nombre_cliente:
            sesion.paso_actual = "PIDIENDO_NOMBRE"
            db.commit()
            await enviar_texto(telefono, "✍️ Para finalizar, escribe tu *nombre y apellido*:")
            return

        await confirmar_reserva_final(db, sesion)
        return

    if sesion.paso_actual == "PIDIENDO_NOMBRE":
        sesion.nombre_cliente = entrada[:90]
        db.commit()
        await confirmar_reserva_final(db, sesion)

async def confirmar_reserva_final(db: Session, sesion: SesionChat):
    datos = sesion.datos_temporales
    fecha_obj = datetime.strptime(f"{datos['fecha']} {datos['hora']}", "%Y-%m-%d %H:%M")
    inicio_local = fecha_obj.replace(tzinfo=ZONA_CHILE)
    fin_local = inicio_local + timedelta(minutes=datos["duracion"])

    puesto = db.query(Puesto).filter(Puesto.id == datos["puesto_id"]).first()

    nueva = Reserva(
        telefono_cliente=sesion.telefono,
        nombre_cliente=sesion.nombre_cliente,
        puesto_id=datos["puesto_id"],
        servicio_id=datos["servicio_id"],
        fecha_inicio=inicio_local.astimezone(timezone.utc),
        fecha_fin=fin_local.astimezone(timezone.utc),
        estado="CONFIRMADA"
    )
    db.add(nueva)
    sesion.paso_actual = "INICIO"
    sesion.datos_temporales = {}
    db.commit()
    db.refresh(nueva)

    await enviar_texto(
        sesion.telefono,
        f"✅ *¡Reserva N° {nueva.id} confirmada!*\n"
        f"📅 {inicio_local.strftime('%d/%m/%Y')} a las {datos['hora']} hrs\n"
        f"🛠️ Servicio: {datos['servicio_nombre']}\n"
        f"👤 Cliente: {sesion.nombre_cliente}\n"
        f"📍 Asignado: {puesto.nombre if puesto else 'General'}\n\n"
        f"Escribe *hola* en cualquier momento para ver o cancelar tu hora."
    )