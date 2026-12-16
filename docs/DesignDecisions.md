# Design Decisions

## Ship Docs Inside The Sandbox

The tutorial and docs ship inside each sandbox instead of being hosted as a
static website:

- **No CDN is needed.** PVE hosts are naturally distributed, and each can host
  only a limited number of sandboxes, usually just dozens.
- **Docs match the sandbox.** We can pin the proper doc version to a sandbox
  for its whole lifecycle.
- **Users are already authenticated.** Their JWT lets them send a doc to their
  agent for questions in a single click (**Send to AI**).

## Stream The Browser At 15 FPS

The `web_browser` service sets two separate rates in `sandbox_server.yml`:

- **Screen rate** (`NEKO_DESKTOP_SCREEN`): how often the virtual display
  refreshes, which is how often Chromium redraws the page.
- **Capture rate** (`NEKO_CAPTURE_VIDEO_PIPELINE`): how many frames per second
  Neko captures and encodes for each viewer. Neko's default is 25 fps whatever
  the screen rate is.

The earlier setting, 25 fps capture with the screen at 6 Hz, encoded 25 fps
while the picture changed only 6–7 times a second, so most of the encoding
went into repeated frames.

Measured on a 2-vCPU sandbox on a PVE host whose CPU was already saturated,
with one WebRTC viewer about 127 ms away:

| Capture fps @ screen rate | CPU per viewer (cores) | Picture changes/s | Typing delay, median |
|---|---|---|---|
| 25@6 | +0.6–0.75 | 6–7 | 437–517 ms |
| 25@30 | +0.65–0.95 | about 22 | 346–435 ms |
| 15@15 | +0.4–0.55 | about 14 | 460–480 ms |
| 10@10 | +0.35–0.55 | about 10 | 513–575 ms |

- **Encoding cost follows the capture rate.** Neko uses no CPU with nobody
  watching. Raising the screen rate and using the faster encoder setting
  (`cpu-used=16`) changed little.
- **15@15 is the choice.** It saves about 0.2 cores per viewer compared with
  25@6 and doubles how often the picture changes, with the same typing delay.
- **25@30 types faster but costs the most CPU.** It does not fit a host where
  25 sandboxes share 12 threads: idle sandboxes alone use about 0.33 cores each.
- **Typing delay is mostly not the frame rate.** Encoding, the viewer's jitter
  buffer and CPU time taken by the overloaded host dominate it. Making typing
  feel fast needs CPU headroom on the host, e.g. admitting sandboxes by CPU as
  well as memory.
- **The capture rate is set as a full GStreamer pipeline.** Setting only
  `fps` in Neko's pipeline config makes Neko write `target-bitrate` as
  `1.9968e+06`, and the encoder does not start.
