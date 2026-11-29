# Bot de reservas WhatsApp — The Lodge Barbería

Dos servicios locales que se comunican por HTTP:

```
[WhatsApp] <-> [puente_wsp :3000] <-> [bot_reservas_wsp :8000] <-> [agenda.db]
```

- **puente_wsp**: Node + Baileys. Mantiene la sesión de WhatsApp (QR) y solo reenvía mensajes. No guarda estado.
- **bot_reservas_wsp**: FastAPI. Flujo de agendamiento, disponibilidad y base de datos SQLite.

## Primera vez

```powershell
cd C:\Repositorio\bot-reservas-wsp\bot_reservas_wsp
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed.py
```

`seed.py` carga los servicios y profesionales de The Lodge. Los servicios que no se agendan por WhatsApp (membresías, domicilio, evento empresa) quedan con `activo=False`.

## Probar sin WhatsApp (simulador)

Con `MODO_ENVIO=simulador` en el `.env`:

```powershell
cd C:\Repositorio\bot-reservas-wsp\bot_reservas_wsp
.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Abrir http://127.0.0.1:8000/simulador y escribir `hola`. No hace falta levantar el puente.

- Cambiando el teléfono del simulador pruebo como otro cliente.
- **Reiniciar chat** borra la conversación de ese teléfono (no las reservas).
- Panel del local en http://127.0.0.1:8000/panel (también con el botón **Abrir panel** del simulador).
- Para empezar con la base limpia: detener el backend, borrar `agenda.db` y correr `python seed.py`. **Hay que hacerlo cada vez que cambian las tablas** (por ejemplo, al bajar cambios de `models.py`), porque SQLite no agrega columnas nuevas solo.

## Probar entre dos personas (túnel)

Para que otra persona pruebe el simulador desde su PC, usando la misma agenda. Lo levanta solo uno de los dos.

1. Instalar cloudflared (una sola vez): `winget install --id Cloudflare.cloudflared`
2. Con el backend corriendo, en otra terminal:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8000
   ```
3. Copiar la dirección que aparece (`https://algo.trycloudflare.com`) y compartirla terminada en `/simulador`.
4. Cada persona usa un **teléfono distinto** en el campo de arriba del simulador (ej: `56911111111` y `56922222222`). Son clientes distintos agendando en la misma agenda.

Mientras el túnel esté abierto, cualquiera con el link puede ver el simulador, `/reservas` y `/mensajes`. Usarlo solo con datos de prueba y cerrarlo con `Ctrl + C` al terminar. La dirección cambia cada vez que se levanta.

## Comandos en CMD

El README usa PowerShell. En CMD cambian estos:

| PowerShell | CMD |
| --- | --- |
| `.venv\Scripts\Activate.ps1` | `.venv\Scripts\activate.bat` |
| `Copy-Item .env.example .env` | `copy .env.example .env` |
| `Remove-Item agenda.db` | `del agenda.db` |

## Panel del local

http://127.0.0.1:8000/panel

- **Agenda**: reservas del día con hora, cliente, teléfono (abre WhatsApp), servicio, barbero y precio. Se cambia de día con las flechas o el calendario, y se filtra por barbero.
- Botones por reserva: **✓ Asistió**, **✗ No vino**, **Cancelar** (pide confirmación) y **Deshacer**.
- Resumen del día: reservas, por atender, asistieron, no vinieron y total estimado.
- **Clientes**: todos los registrados con sus reservas, asistencias, faltas, última visita y próxima hora.
- Se actualiza solo cada 30 segundos.

Para pedir clave al entrar, definir `PANEL_CLAVE=algo-seguro` en el `.env` y reiniciar el backend. Vacío = sin clave (solo para pruebas locales). **Siempre poner clave si se expone con el túnel o en un servidor.**

## Usar con WhatsApp real

1. En el `.env`, cambiar a `MODO_ENVIO=puente`.
2. Terminal 1:
   ```powershell
   cd C:\Repositorio\bot-reservas-wsp\puente_wsp
   npm install
   node index.js
   ```
   Escanear el QR desde la app de WhatsApp del número del bot (Dispositivos vinculados).
3. Terminal 2: levantar el backend como arriba.

Si el puente dice que la sesión se cerró, borrar la carpeta `puente_wsp\sesion_wsp` y volver a escanear.

## Flujo del bot

`hola` → menú numerado (1 agendar / 2 cancelar una hora / 3 salir) → servicio → profesional → día → mañana o tarde (si hay más de 10 horas) → hora → datos del cliente (solo la primera vez, en un mensaje: `Nombre Apellido / número`) → confirmar.

Los clientes quedan registrados en la tabla `clientes` y se ven en http://127.0.0.1:8000/clientes. Desde la confirmación pueden elegir *Cambiar mis datos*. Para probar el registro de un cliente nuevo en el simulador, cambiar el teléfono de arriba.

En cualquier paso: `volver` retrocede, `salir` termina, `cancelar hora` abre las reservas activas. Las opciones se pueden elegir por número o escribiendo el nombre.

## Configuración

- Datos del negocio, horario por día, intervalo entre horas y cuántos días mostrar: `app/config.py` (`NEGOCIO`).
- Servicios y profesionales: tablas `servicios` y `profesionales` (carga inicial en `seed.py`).
- `dias_permitidos` en un servicio limita los días (0 = lunes … 6 = domingo). Ej: Cobs Rugby = `0,1,2`.

## Nunca subir al repo

`sesion_wsp/` (credenciales de WhatsApp), `agenda.db` (datos de clientes) y `.env`. Ya están en el `.gitignore`.
