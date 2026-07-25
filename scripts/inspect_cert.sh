#!/bin/bash

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 <IP> <SNI> [PORT]"
    echo "Example: $0 1.2.3.4 domain.com 8443"
    exit 1
fi

IP="$1"
SNI="$2"
PORT="${3:-443}"

openssl s_client -connect "${IP}:${PORT}" -servername "${SNI}" </dev/null 2>/dev/null | \
    openssl x509 -noout -issuer -dates -fingerprint -sha256 -ext subjectAltName
