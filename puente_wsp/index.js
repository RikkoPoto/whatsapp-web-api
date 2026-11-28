const {
    default: makeWASocket,
    useMultiFileAuthState,
    DisconnectReason
} = require('@whiskeysockets/baileys');
const express = require('express');
const axios = require('axios');
const qrcode = require('qrcode-terminal');
const pino = require('pino');

const app = express();
app.use(express.json());

let sock;
const FASTAPI_WEBHOOK = 'http://127.0.0.1:8000/webhook';

// Guarda el JID original (@lid o @s.whatsapp.net) y el menú activo de cada teléfono
const jidPorTelefono = new Map();
const menusActivos = new Map();

const EMOJIS_NUM = ['1️⃣', '2️⃣', '3️⃣', '4️⃣', '5️⃣', '6️⃣', '7️⃣', '8️⃣', '9️⃣', '🔟'];

function extraerTelefono(jid) {
    return jid.split('@')[0].split(':')[0].replace(/\D/g, '');
}

async function reenviarAFastAPI(telefono, texto) {
    try {
        await axios.post(FASTAPI_WEBHOOK, {
            event: 'message',
            payload: { from: telefono, fromMe: false, body: texto }
        });
    } catch (err) {
        console.error('[ERROR FASTAPI]', err.message);
    }
}

async function iniciarWhatsApp() {
    const { state, saveCreds } = await useMultiFileAuthState('sesion_wsp');
    sock = makeWASocket({
        auth: state,
        logger: pino({ level: 'silent' })
    });

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
        if (qr) {
            console.log('\nEscanea este QR desde WhatsApp > Dispositivos vinculados:\n');
            qrcode.generate(qr, { small: true });
        }
        if (connection === 'close') {
            const reconectar = lastDisconnect?.error?.output?.statusCode !== DisconnectReason.loggedOut;
            if (reconectar) iniciarWhatsApp();
        } else if (connection === 'open') {
            console.log('WhatsApp conectado y listo en Windows.');
        }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {
        if (type !== 'notify') return;
        for (const msg of messages) {
            if (!msg.message || msg.key.fromMe) continue;
            const remitente = msg.key.remoteJid;
            if (!remitente || remitente.endsWith('@g.us') || remitente === 'status@broadcast') continue;

            const raw = (
                msg.message.conversation ||
                msg.message.extendedTextMessage?.text ||
                ''
            ).trim();
            if (!raw) continue;

            const telefono = extraerTelefono(remitente);
            jidPorTelefono.set(telefono, remitente);

            const mapa = menusActivos.get(telefono);
            let textoFinal = raw;

            if (mapa && mapa[raw]) {
                textoFinal = mapa[raw];
                menusActivos.delete(telefono);
            } else if (['hola', 'menu', 'inicio', 'cancelar', 'salir', 'volver'].includes(raw.toLowerCase())) {
                menusActivos.delete(telefono);
            }

            console.log(`[WSP ENTRANTE] ${telefono}: "${raw}" -> "${textoFinal}"`);
            await reenviarAFastAPI(telefono, textoFinal);
        }
    });
}

app.post('/api/sendText', async (req, res) => {
    try {
        const { chatId, text } = req.body;
        const telefono = extraerTelefono(chatId);
        const destino = jidPorTelefono.get(telefono) || `${telefono}@s.whatsapp.net`;

        menusActivos.delete(telefono);
        await sock.sendMessage(destino, { text });
        res.json({ ok: true });
    } catch (err) {
        console.error('[ERROR SENDTEXT]', err.message);
        res.status(500).json({ error: err.message });
    }
});

app.post('/api/sendMenu', async (req, res) => {
    try {
        const { chatId, text, options, allowBack } = req.body;
        const telefono = extraerTelefono(chatId);
        const destino = jidPorTelefono.get(telefono) || `${telefono}@s.whatsapp.net`;

        const mapa = {};
        const lineas = options.map((opt, idx) => {
            const num = String(idx + 1);
            const icono = EMOJIS_NUM[idx] || `*${num}.*`;
            mapa[num] = opt.id;
            if (opt.alias) {
                mapa[opt.alias.toLowerCase()] = opt.id;
            }
            const desc = opt.description ? ` (${opt.description})` : '';
            return `${icono} ${opt.title}${desc}`;
        });

        menusActivos.set(telefono, mapa);

        const pie = allowBack
            ? 'Escribe el número, o *volver* para regresar.'
            : 'Escribe el número de tu opción.';

        const mensajeCompleto = `${text}\n\n${lineas.join('\n')}\n\n${pie}`;
        await sock.sendMessage(destino, { text: mensajeCompleto });
        res.json({ ok: true });
    } catch (err) {
        console.error('[ERROR SENDMENU]', err.message);
        res.status(500).json({ error: err.message });
    }
});

app.listen(3000, () => {
    console.log('Puente WhatsApp corriendo en http://127.0.0.1:3000');
    iniciarWhatsApp();
});