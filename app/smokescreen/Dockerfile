FROM golang:1.26.11-trixie AS builder

RUN CGO_ENABLED=0 go install \
    github.com/stripe/smokescreen/v2@a1f32393632a01b7d1d09bf7a3ca21b0a2736e67

FROM debian:trixie-20261020-slim

COPY --from=builder /go/bin/smokescreen /usr/local/bin/smokescreen

USER nobody

CMD ["smokescreen"]
