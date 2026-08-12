FROM cloakhq/cloakbrowser@sha256:62d4aa2d89525757e477df822ceb39bffcfbd9956c073b2ce84a7fee4f5ff5ea AS cloakbrowser
FROM ghcr.io/m1k1o/neko/chromium:3.0.10

# Keep Neko's Xorg/WebRTC stack and replace only the Chromium executable.
COPY --from=cloakbrowser /root/.cloakbrowser/chromium-146.0.7680.177.5/ /opt/cloakbrowser/
COPY --from=cloakbrowser /app/BINARY-LICENSE.md /usr/share/doc/cloakbrowser/BINARY-LICENSE.md
