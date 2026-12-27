<p align="center"><img src="fermax_meet_local/logo.png" alt="Fermax MEET Local" width="520"></p>

# Fermax MEET Local — servidor de eventos para Home Assistant

[![Añadir repositorio a Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FDIAZGZA%2Fha_addon_fermax_meet_local)

Lleva los avisos de tu placa **Fermax MEET** (p. ej. **MARINE** o **Milo 1L**) a
**Home Assistant** **en local, sin la nube de Fermax ni el dongle** del Software de
Gestión.

Las placas MEET pueden empujar sus eventos a una **"IP del software de gestión"**.
Este add-on se pone en ese sitio: escucha en el **puerto 9800**, recibe la
**pulsación del botón** y la **foto del visitante**, y lo lleva a HA (evento,
instantánea, panel y API en la LAN).

```
Placa Fermax MEET  ──(TCP :9800, botón + foto)──▶  este add-on  ──▶  Home Assistant
```

> Complementa al add-on [Fermax MEET SIP](https://github.com/DIAZGZA/ha_addon_fermax_meet_sip)
> (vídeo/audio/abrir puerta por SIP): aquí el objetivo es el **aviso de timbre + foto
> en local**, sin depender de la nube.

## Instalación

1. **Ajustes → Complementos → Tienda de complementos → ⋮ → Repositorios**.
2. Añade `https://github.com/DIAZGZA/ha_addon_fermax_meet_local` (o usa el botón de arriba).
3. Instala **Fermax MEET Local**, arráncalo y, en la placa, pon la **IP del software
   de gestión** apuntando a Home Assistant (puerto 9800). Ver [DOCS](fermax_meet_local/DOCS.md).

## Red

Todo es **local**. Si la placa está en otra red/ISP, haz que Home Assistant llegue
a ella (misma LAN o **VPN**). La conectividad la pones tú.

## Licencia

MIT. El mecanismo de recepción se basa en el trabajo del proyecto comunitario de
Dave Code Ruiz (*fermax_meet_me_mqtt_homeassistant*).
