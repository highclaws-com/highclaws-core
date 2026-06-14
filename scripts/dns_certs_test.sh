#!/bin/bash

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <IP> <SNI>"
    echo "Example: $0 1.2.3.4 domain.com"
    exit 1
fi

IP="$1"
SNI="$2"

openssl s_client -connect "${IP}:443" -servername "${SNI}" </dev/null 2>/dev/null | openssl x509 -noout -dates -fingerprint -sha256 -ext subjectAltName
