#!/usr/bin/with-contenv bashio
# shellcheck shell=bash
bashio::log.info "Iniciando Fermax MEET Local..."
exec python3 /app/server.py
