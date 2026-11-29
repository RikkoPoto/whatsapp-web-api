const {
    default: makeWASocket,
    useMultiFileAuthState,
    DisconnectReason
} = require('@whiskeysockets/baileys');
const express = require('express');
const axios = require('axios');
const qrcode = require('qrcode-terminal');
const pino = require('pino');

const PUERTO = Number(process.env.PUERTO || 3000);
const WEBHOOK_BACKEND = process.env.WEBHOOK_BACKEND || 'http://127.0.0.1:8000/webhook';
const CARPETA_SESION = process.env.CARPETA_SESION || 'sesion_wsp';
const EMOJIS_NUM = ['1️⃣', '2️⃣', '3️⃣', '4️⃣', '5️⃣', '6️⃣', '7️⃣', '8️⃣', '9️⃣', '🔟'];

const app = express();
app.use(express.json());

let sock;
const jidPorTelefono = new Map();

function extraerTelefono(jid) {
    return jid.split('@')[0].split(':')[0].replace(/\D/g, '');
}

function destinoPara(chatId) {
    const telefono = extraerTelefono(chatId);
    return jidPorTelefono.get(telefono) || `${telefono}@s.whatsapp.net`;
}

async function reenviarAlBackend(telefono, texto, nombre) {
    try {
        await axios.post(WEBHOOK_BACKEND, {
            event: 'message',
            payload: { from: telefono, fromMe: false, body: texto, name: nombre || null }
        });
    } catch (err) {
        console.error('[ERROR BACKEND]', err.message);
    }
}

async function iniciarWhatsApp() {
    const { state, saveCreds } = await useMultiFileAuthState(CARPETA_SESION);
    sock = makeWASocket({ auth: state, logger: pino({ level: 'silent' }) });

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
        if (qr) {
            console.log('\nEscanea este QR desde WhatsApp > Dispositivos vinculados:\n');
            qrcode.generate(qr, { small: true });
        }
        if (connection === 'close') {
            const codigo = lastDisconnect?.error?.output?.statusCode;
            if (codigo === DisconnectReason.loggedOut) {
                console.log(`Sesión cerrada desde el teléfono. Borra la carpeta "${CARPETA_SESION}" y vuelve a iniciar para escanear un QR nuevo.`);
                return;
            }
            iniciarWhatsApp();
        } else if (connection === 'open') {
            console.log('WhatsApp conectado.');
        }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {
        if (type !== 'notify') return;
        for (const msg of messages) {
            if (!msg.message || msg.key.fromMe) continue;
            const remitente = msg.key.remoteJid;
            if (!remitente || remitente.endsWith('@g.us') || remitente === 'status@broadcast') continue;

            const texto = (
                msg.message.conversation ||
                msg.message.extendedTextMessage?.text ||
                ''
            ).trim();
            if (!texto) continue;

            const telefono = extraerTelefono(remitente);
            jidPorTelefono.set(telefono, remitente);

            console.log(`[ENTRANTE] ${telefono}: ${texto}`);
            await reenviarAlBackend(telefono, texto, msg.pushName);
        }
    });
}

app.post('/api/sendText', async (req, res) => {
    try {
        const { chatId, text } = req.body;
        await sock.sendMessage(destinoPara(chatId), { text });
        res.json({ ok: true });
    } catch (err) {
        console.error('[ERROR SENDTEXT]', err.message);
        res.status(500).json({ error: err.message });
    }
});

app.post('/api/sendMenu', async (req, res) => {
    try {
        const { chatId, text, options = [], allowBack } = req.body;
        const lineas = options.map((opt, i) => {
            const icono = EMOJIS_NUM[i] || `*${i + 1}.*`;
            const desc = opt.description ? ` (${opt.description})` : '';
            return `${icono} ${opt.title}${desc}`;
        });
        const pie = allowBack ? 'Escribe el número, o *volver* para regresar.' : 'Escribe el número de tu opción.';
        await sock.sendMessage(destinoPara(chatId), { text: `${text}\n\n${lineas.join('\n')}\n\n${pie}` });
        res.json({ ok: true });
    } catch (err) {
        console.error('[ERROR SENDMENU]', err.message);
        res.status(500).json({ error: err.message });
    }
});

app.listen(PUERTO, '127.0.0.1', () => {
    console.log(`Puente WhatsApp en http://127.0.0.1:${PUERTO}`);
    iniciarWhatsApp();
});
