#!/usr/bin/env python3
"""
Fermax MEET Local – servidor de eventos.

Las placas Fermax MEET (p. ej. MARINE, Milo 1L…) pueden tener configurada una
"IP del software de gestión". Cuando alguien **pulsa el botón de llamada**, la
placa abre una conexión TCP a esa IP en el **puerto 9800** y envía un paquete con
una **foto JPEG** del visitante (con una pequeña cabecera binaria y, a veces, el
identificador del dispositivo como dígitos ASCII al principio).

Este add-on hace de ese "software de gestión": escucha en el 9800, recibe la
pulsación y la foto, la guarda como instantánea, lo registra, y lo lleva a Home
Assistant (evento + sensor por el panel + API en la LAN). Todo en local, sin la
nube de Fermax y sin dongle. La conectividad con la placa (misma LAN o VPN) la
pones tú.
"""

import asyncio
import json
import os
import struct
import time
from urllib.parse import parse_qs

from aiohttp import web, ClientSession, ClientTimeout

OPTIONS_PATH = "/data/options.json"
DATA_DIR = "/data"
SNAP = os.path.join(DATA_DIR, "snapshot.jpg")
PORT_PUSH = 9800          # la placa empuja aquí (IP del software de gestión)
PORT_API = 8096           # API LAN para paneles externos
PORT_PANEL = 8099         # panel ingress

STATE = {
    "ringing": False,
    "last_device": None,
    "last_ip": None,
    "last_time": None,
    "has_image": False,
    "history": [],          # últimos eventos de llamada (botón)
    "access": [],           # últimos accesos: RFID / cara / alarma / puerta
    "last_rfid": None,      # último paso de tarjeta
    "log": [],
}


def load_options():
    try:
        with open(OPTIONS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


OPTS = load_options()
EVENT_NAME = str(OPTS.get("event_name") or "fermax_meet_call").strip()
RFID_EVENT_NAME = str(OPTS.get("rfid_event_name") or "fermax_meet_rfid").strip()
RINGING_SECONDS = int(OPTS.get("ringing_seconds") or 5)
API_TOKEN = str(OPTS.get("api_token") or "").strip()
LOG_LEVEL = str(OPTS.get("log_level") or "info")


def log(level, msg):
    if level == "debug" and LOG_LEVEL != "debug":
        return
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{level.upper()}] {msg}"
    print(line, flush=True)
    STATE["log"].insert(0, line)
    del STATE["log"][300:]


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


async def ha_fire_event(session, event_name, data):
    """Dispara un evento en Home Assistant por el proxy del Supervisor."""
    tok = os.environ.get("SUPERVISOR_TOKEN")
    if not tok:
        return
    url = f"http://supervisor/core/api/events/{event_name}"
    try:
        async with session.post(url, headers={"Authorization": f"Bearer {tok}"},
                                json=data, timeout=ClientTimeout(total=10)) as r:
            await r.read()
    except Exception as e:
        log("debug", f"no se pudo disparar el evento HA: {e}")


# ---------------------------------------------------------------------------
# Listener del puerto 9800 (la placa empuja aquí)
# ---------------------------------------------------------------------------
async def _read_exactly(reader, n):
    return await reader.readexactly(n)


async def handle_push(reader, writer, session):
    peer = writer.get_extra_info("peername")
    ip = peer[0] if peer else "?"
    log("info", f"conexión de la placa desde {ip}")
    try:
        # cabecera: 4 x uint32 little-endian (3 prefijos + longitud de contenido)
        head = await asyncio.wait_for(_read_exactly(reader, 16), timeout=10)
        p1, p2, p3, clen = struct.unpack("<IIII", head)
        if clen <= 0 or clen > 20_000_000:
            log("warn", f"longitud de contenido no válida: {clen}")
            return
        data = await asyncio.wait_for(_read_exactly(reader, clen), timeout=15)
        log("debug", f"recibidos {len(data)} bytes (prefijos {p1:#x},{p2:#x},{p3:#x})")

        # identificador del dispositivo = dígitos ASCII iniciales (si los hay)
        device = b""
        while data[:1].isdigit():
            device += data[:1]
            data = data[1:]
        while data[:1] in b" \x00":
            data = data[1:]
        device = device.decode("ascii", "ignore") or None

        got_image = False
        if data.startswith(b"\xFF\xD8\xFF"):          # JPEG
            if b"\xFF\xD9" in data:
                data = data.split(b"\xFF\xD9", 1)[0] + b"\xFF\xD9"
            else:
                data = data + b"\xFF\xD9"
            try:
                with open(SNAP, "wb") as f:
                    f.write(data)
                got_image = True
                log("info", f"foto del visitante guardada ({len(data)} bytes)")
            except Exception as e:
                log("warn", f"no se pudo guardar la foto: {e}")

        _on_event(device, ip, got_image)
        await ha_fire_event(session, EVENT_NAME, {
            "ip": ip, "device": device, "has_image": got_image, "time": now_iso(),
        })
        # aviso tipo "timbre": ringing ON y luego OFF
        asyncio.ensure_future(_ring_off())
    except asyncio.IncompleteReadError:
        log("debug", "conexión cerrada antes de completar el paquete")
    except Exception as e:
        log("warn", f"error procesando el evento de la placa: {e}")
    finally:
        try:
            writer.close()
        except Exception:
            pass


def _on_event(device, ip, got_image):
    STATE["ringing"] = True
    STATE["last_device"] = device
    STATE["last_ip"] = ip
    STATE["last_time"] = now_iso()
    STATE["has_image"] = got_image or STATE["has_image"]
    STATE["history"].insert(0, {
        "time": now_iso(), "device": device, "ip": ip, "image": got_image,
    })
    del STATE["history"][100:]
    log("info", f"*** LLAMADA (botón) *** dispositivo={device or '?'} ip={ip} "
                f"foto={'sí' if got_image else 'no'}")


async def _ring_off():
    await asyncio.sleep(RINGING_SECONDS)
    STATE["ringing"] = False


# ---------------------------------------------------------------------------
# Webhook de accesos (RFID / cara / alarma / puerta)
# ---------------------------------------------------------------------------
def _lc(d):
    return {(k.lower() if isinstance(k, str) else k): v for k, v in d.items()}


def _pick(d, keys):
    for k in keys:
        if k in d and str(d[k]).strip() != "":
            return str(d[k]).strip()
    return None


async def collect_params(request):
    """Reúne parámetros de la query y del cuerpo (JSON, form o x-www-form)."""
    params = dict(request.query)
    try:
        if request.body_exists:
            ctype = (request.headers.get("Content-Type") or "").lower()
            if "json" in ctype:
                body = await request.json()
                if isinstance(body, dict):
                    params.update({str(k): v for k, v in body.items()})
            else:
                post = await request.post()
                if post:
                    params.update({str(k): v for k, v in post.items()})
                else:
                    raw = await request.text()
                    if raw and "=" in raw:
                        for k, v in parse_qs(raw).items():
                            params[k] = v[0] if v else ""
    except Exception:
        pass
    return params


# ---------------------------------------------------------------------------
# Panel (ingress) + API LAN
# ---------------------------------------------------------------------------
PANEL = """<!doctype html><html lang=es><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Fermax MEET Local</title>
<style>
 body{font-family:system-ui,Segoe UI,Arial;margin:0;background:#0f172a;color:#e2e8f0}
 .wrap{padding:16px;max-width:760px;margin:0 auto}
 h1{font-size:19px;margin:0 0 12px}
 .card{background:#1e293b;border-radius:12px;padding:14px 16px;margin-bottom:14px}
 .b{padding:3px 10px;border-radius:20px;font-size:12px;font-weight:700}
 .on{background:#065f46;color:#d1fae5}.off{background:#334155;color:#cbd5e1}
 img{max-width:100%;border-radius:10px;display:block}
 .ev{font-size:13px;padding:6px 0;border-bottom:1px solid #334155}
 small{color:#94a3b8}
 pre{white-space:pre-wrap;font-size:11px;color:#94a3b8;max-height:200px;overflow:auto}
</style></head><body><div class=wrap>
<h1>🔔 Fermax MEET Local</h1>
<div class=card><div id=st><small>—</small></div></div>
<div class=card><h3>Último visitante</h3><img id=img alt="sin imagen todavía"
 src="" onerror="this.style.display='none'"></div>
<div class=card><h3>Eventos (llamadas)</h3><div id=hist><small>sin eventos todavía</small></div></div>
<div class=card><h3>Accesos / RFID</h3><div id=acc><small>sin accesos todavía</small></div></div>
<div class=card><h3>Log</h3><pre id=log></pre></div>
</div><script>
function esc(s){return (s==null?'':String(s)).replace(/[&<>]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;'}[c];});}
async function tick(){
 try{const r=await fetch('status');const d=await r.json();
  document.getElementById('st').innerHTML='<span class="b '+(d.ringing?'on':'off')+'">'+
    (d.ringing?'LLAMANDO':'en espera')+'</span> &nbsp;<small>último: '+
    (d.last_time?esc(d.last_time).replace('T',' '):'—')+(d.last_ip?(' · '+esc(d.last_ip)):'')+'</small>';
  var img=document.getElementById('img');
  if(d.has_image){img.style.display='';img.src='snapshot.jpg?t='+Date.now();}
  document.getElementById('hist').innerHTML=(d.history&&d.history.length?d.history.map(function(h){
    return '<div class=ev><b>'+esc(h.device||'placa')+'</b> <small>'+esc(h.ip||'')+' · '+
      esc((h.time||'').replace('T',' '))+(h.image?' · 📷':'')+'</small></div>';}).join('')
    :'<small>sin eventos todavía</small>');
  var ic={card:'💳',face:'🙂',alarm:'🚨',lock:'🔓',talk:'🎙️'};
  document.getElementById('acc').innerHTML=(d.access&&d.access.length?d.access.map(function(a){
    var who=a.card?('tarjeta '+esc(a.card)):(a.user?esc(a.user):esc(a.kind));
    return '<div class=ev>'+(ic[a.kind]||'🔔')+' <b>'+who+'</b> <small>'+
      (a.user&&a.card?(esc(a.user)+' · '):'')+(a.door?('puerta '+esc(a.door)+' · '):'')+
      esc((a.time||'').replace('T',' '))+(a.ip?(' · '+esc(a.ip)):'')+'</small></div>';}).join('')
    :'<small>sin accesos todavía</small>');
  document.getElementById('log').textContent=(d.log||[]).slice(0,60).join('\\n');
 }catch(e){}
}
tick();setInterval(tick,2000);
</script></body></html>"""


async def start_servers():
    session = ClientSession()
    app = web.Application()

    async def index(_):
        return web.Response(text=PANEL, content_type="text/html")

    async def status(_):
        return web.json_response(STATE)

    async def snapshot(_):
        if not os.path.exists(SNAP):
            return web.Response(status=404, text="sin imagen")
        return web.FileResponse(SNAP, headers={"Cache-Control": "no-store"})

    def authed(request):
        if not API_TOKEN:
            return True
        tok = request.headers.get("X-Token") or request.query.get("token") or ""
        return tok == API_TOKEN

    async def api_state(request):
        if not authed(request):
            return web.json_response({"error": "token"}, status=403)
        return web.json_response({
            "ringing": STATE["ringing"], "device": STATE["last_device"],
            "ip": STATE["last_ip"], "time": STATE["last_time"],
            "has_image": STATE["has_image"], "last_rfid": STATE["last_rfid"],
        })

    async def webhook(request):
        """Recibe eventos de acceso (RFID/cara/alarma/puerta) del MMS o de la placa.

        Acepta GET o POST, y los datos por query, JSON o formulario. El tipo de
        evento se toma de la ruta (/card, /face, /alarm, /lock) o de un campo
        (type/event/action). Se intenta extraer tarjeta/usuario/puerta/dispositivo
        de los nombres de campo más habituales; el resto queda en `raw`.
        """
        if not authed(request):
            return web.json_response({"error": "token"}, status=403)
        params = await collect_params(request)
        low = _lc(params)
        seg = request.path.rstrip("/").rsplit("/", 1)[-1].lower()
        kind = _pick(low, ["type", "event", "action", "evt"]) \
            or (seg if seg in ("card", "face", "alarm", "lock", "talk", "access") else "evento")
        kind = str(kind).lower()
        card = _pick(low, ["card", "cardnumber", "card_number", "rfid", "tag", "code", "uid"])
        user = _pick(low, ["user", "username", "name", "apt", "apartment", "unit"])
        door = _pick(low, ["door", "relay", "lock", "output", "gate", "acc", "rele"])
        device = _pick(low, ["mac", "device", "sn", "serial", "id", "dev"])
        ip = request.remote
        is_rfid = ("card" in kind) or (card is not None)
        rec = {"time": now_iso(), "kind": kind, "card": card, "user": user,
               "door": door, "device": device, "ip": ip, "raw": params}
        STATE["access"].insert(0, rec)
        del STATE["access"][100:]
        if is_rfid:
            STATE["last_rfid"] = rec
        log("info", f"*** ACCESO/{kind.upper()} *** tarjeta={card or '-'} "
                    f"usuario={user or '-'} puerta={door or '-'} ip={ip}")
        log("debug", f"webhook datos: {params}")
        ev = RFID_EVENT_NAME if is_rfid else (EVENT_NAME + "_event")
        payload = {k: v for k, v in rec.items() if k != "raw"}
        payload["raw"] = params
        await ha_fire_event(session, ev, payload)
        return web.json_response({"result": "ok", "kind": kind, "card": card})

    app.router.add_get("/", index)
    app.router.add_get("/status", status)
    app.router.add_get("/snapshot.jpg", snapshot)
    app.router.add_get("/api/state", api_state)
    app.router.add_get("/api/snapshot.jpg", snapshot)
    # webhook de accesos: acepta GET y POST en varias rutas
    for path in ("/event", "/webhook", "/card", "/face", "/alarm", "/lock",
                 "/api/event", "/api/webhook"):
        app.router.add_route("*", path, webhook)

    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT_PANEL).start()
    log("info", f"Panel en el puerto {PORT_PANEL} (ingress)")
    try:
        await web.TCPSite(runner, "0.0.0.0", PORT_API).start()
        log("info", f"API LAN en el puerto {PORT_API} "
                    + ("(protegida con token)" if API_TOKEN else "(sin token)"))
    except Exception as e:
        log("warn", f"no se pudo abrir la API LAN: {e}")

    async def on_conn(reader, writer):
        await handle_push(reader, writer, session)

    server = await asyncio.start_server(on_conn, "0.0.0.0", PORT_PUSH)
    log("info", f"Escuchando eventos de la placa en el puerto {PORT_PUSH} "
                f"(pon esta IP como 'IP del software de gestión' en la placa)")
    log("info", f"Evento de Home Assistant (llamada): {EVENT_NAME}")
    log("info", f"Webhook de accesos en el puerto {PORT_API}: POST/GET /event "
                f"(RFID/cara/alarma/puerta) -> evento {RFID_EVENT_NAME}")
    async with server:
        await server.serve_forever()


def main():
    log("info", "Iniciando Fermax MEET Local (servidor de eventos)")
    os.makedirs(DATA_DIR, exist_ok=True)
    asyncio.run(start_servers())


if __name__ == "__main__":
    main()
