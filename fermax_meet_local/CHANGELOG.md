# Cambios

## 0.1.0 — Primera versión
- Servidor local de eventos para placas **Fermax MEET** (MARINE, Milo 1L…): escucha en el **puerto 9800** la pulsación del botón y la **foto del visitante** que envía la placa cuando tiene configurada la "IP del software de gestión".
- Lleva el aviso a **Home Assistant**: dispara el evento configurable (por defecto `fermax_meet_call`), guarda la **instantánea** y la muestra en el **panel** (ingress) con el historial de eventos.
- **API LAN** (puerto 8096) para paneles externos: `/api/state` y `/api/snapshot.jpg` (con `api_token` opcional).
- Funciona **en local, sin la nube de Fermax y sin dongle**. La conectividad con la placa (misma LAN o VPN) la pones tú.
