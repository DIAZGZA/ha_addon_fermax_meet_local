<p align="center"><img src="https://raw.githubusercontent.com/DIAZGZA/ha_addon_fermax_meet_local/main/fermax_meet_local/logo.png" alt="Fermax MEET Local" width="520"></p>

# Fermax MEET Local — documentación

Servidor **local** de eventos para placas **Fermax MEET** (probado contra el
mecanismo del **MARINE** / **Milo 1L**). No usa la nube de Fermax ni el dongle del
Software de Gestión: hace de "software de gestión" para la placa y recibe sus
eventos directamente por la red.

## Cómo funciona

Las placas MEET permiten indicar una **"IP del software de gestión"**. Cuando
alguien **pulsa el botón de llamada**, la placa abre una conexión TCP a esa IP en
el **puerto 9800** y envía un paquete con una **foto JPEG** del visitante (con una
cabecera binaria y, a veces, el identificador del dispositivo al principio).

Este add-on escucha en el **9800**, recibe la pulsación y la foto, y:

- Dispara un **evento de Home Assistant** (por defecto `fermax_meet_call`).
- Guarda la **instantánea** del visitante y la muestra en el **panel**.
- Mantiene un **historial** de eventos.
- Expone una **API en la LAN** (puerto 8096) para paneles externos.

```
Placa Fermax MEET  ──(TCP :9800, botón + foto)──▶  este add-on  ──▶  Home Assistant
```

> Todo ocurre en **local**. Si la placa está en otra red/ISP, haz que Home
> Assistant llegue a ella (misma LAN o **VPN**); la conectividad la pones tú.

## Configuración

| Opción | Qué hace |
|--------|----------|
| `event_name` | Nombre del evento de HA que se dispara en cada pulsación (por defecto `fermax_meet_call`). |
| `rfid_event_name` | Evento de HA que se dispara al recibir un **acceso de tarjeta RFID** (por defecto `fermax_meet_rfid`). |
| `ringing_seconds` | Segundos que el estado queda en "LLAMANDO" tras la pulsación. |
| `api_token` | (Opcional) protege la API LAN del 8096. Mándalo como cabecera `X-Token` o `?token=`. |
| `log_level` | `info` o `debug`. |

## En la placa (Software de gestión MEET)

En la configuración de la placa, pon la **IP del software de gestión** apuntando a
la IP de Home Assistant (o a su IP dentro de la VPN si la placa está en otra red).
El puerto es el **9800**.

## Evento en Home Assistant

En cada pulsación se dispara el evento configurado. Ejemplo de automatización:

```yaml
automation:
  - alias: "Timbre Fermax (local)"
    trigger:
      - platform: event
        event_type: fermax_meet_call
    action:
      - service: notify.movil
        data:
          title: "Timbre"
          message: "Alguien llama a la puerta"
```

## API LAN (puerto 8096)

| Ruta | Qué hace |
|------|----------|
| `GET /api/state` | Estado: si está "llamando", dispositivo, IP y hora del último aviso |
| `GET /api/snapshot.jpg` | Última **foto** del visitante (JPEG) |

Protégela poniendo un `api_token` en la configuración y mándalo como
`X-Token: <token>` o `?token=<token>`.

## Webhook de accesos (RFID / cara / alarma / puerta)

Además de la llamada del botón, el add-on puede recibir **eventos de acceso** por
HTTP en el puerto **8096**. Útil para llevar a HA el uso de **tarjetas RFID**.

**Rutas** (aceptan **GET** o **POST**): `/event`, `/webhook`, `/card`, `/face`,
`/alarm`, `/lock`. Los datos pueden ir por **query**, **JSON** o **formulario**.

- El **tipo** de evento se toma de la ruta (`/card`, `/face`…) o de un campo
  `type`/`event`/`action`.
- Se intentan extraer: **tarjeta** (`card`, `cardnumber`, `rfid`, `tag`, `code`,
  `uid`), **usuario** (`user`, `name`, `apt`…), **puerta** (`door`, `relay`,
  `lock`…) y **dispositivo** (`mac`, `sn`, `id`…). Lo demás queda en `raw`.
- Se dispara el evento de HA `rfid_event_name` (por defecto `fermax_meet_rfid`)
  para tarjetas, o `<event_name>_event` para el resto.

### ¿De dónde salen los eventos RFID?

- **Desde el MMS** (Software de Gestión MEET, con dongle): activa el webhook
  `card` en `bin/msg.xml` (sección `redirect`) apuntando a
  `http://<IP-de-HA>:8096/card`. Es la vía fiable (tarjeta, usuario, hora, acceso).
- **Desde la placa**: solo si tu modelo reenvía los accesos por HTTP a esa URL.

### Ejemplo de prueba

```bash
curl "http://<IP-de-HA>:8096/card?card=0123456789&user=Portal&door=1"
```

### Automatización en Home Assistant

```yaml
automation:
  - alias: "Acceso con tarjeta"
    trigger:
      - platform: event
        event_type: fermax_meet_rfid
    action:
      - service: notify.movil
        data:
          message: "Acceso con tarjeta {{ trigger.event.data.card }}"
```
