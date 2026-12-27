# Cambios

## 0.2.0 — Receptor de webhooks de accesos (RFID)
- Nuevo **webhook** en el puerto 8096 (y por ingress): acepta **GET o POST** en `/event`, `/webhook`, `/card`, `/face`, `/alarm`, `/lock` con datos por **query, JSON o formulario**.
- Pensado para recibir eventos de **tarjeta RFID** (y cara/alarma/puerta) del **MMS** (webhook `card` de `msg.xml`) o de la placa si los reenvía por HTTP.
- Extrae tarjeta/usuario/puerta/dispositivo de los nombres de campo habituales; el resto va en `raw`.
- Dispara en Home Assistant el evento **`rfid_event_name`** (por defecto `fermax_meet_rfid`) para tarjetas, o `<event_name>_event` para los demás.
- Nuevo apartado **Accesos / RFID** en el panel, con historial.
- Protegible con `api_token` (cabecera `X-Token` o `?token=`).


## 0.1.0 — Primera versión
- Servidor local de eventos para placas **Fermax MEET** (MARINE, Milo 1L…): escucha en el **puerto 9800** la pulsación del botón y la **foto del visitante** que envía la placa cuando tiene configurada la "IP del software de gestión".
- Lleva el aviso a **Home Assistant**: dispara el evento configurable (por defecto `fermax_meet_call`), guarda la **instantánea** y la muestra en el **panel** (ingress) con el historial de eventos.
- **API LAN** (puerto 8096) para paneles externos: `/api/state` y `/api/snapshot.jpg` (con `api_token` opcional).
- Funciona **en local, sin la nube de Fermax y sin dongle**. La conectividad con la placa (misma LAN o VPN) la pones tú.
