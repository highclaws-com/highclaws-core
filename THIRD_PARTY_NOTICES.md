# Third-Party Software Notices

This inventory covers the principal software directly referenced by the
Dockerfiles, deployment manifests, dependency manifests, and submodules of
this repository, as reviewed on 2026-12-21. Exact versions are pinned in those
files. Package lockfiles and container base images contain additional
transitive components under their own licenses. Before distributing a
release, generate and ship version-specific notices from the exact built
artifacts; this file is not a substitute for those notices or legal advice.

## Runtime services and base images

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| Apache Guacamole and guacd | Copied files in `app/sandbox_mgr`; runtime images in `sandbox_server.yml` | Apache-2.0, with bundled third-party notices | Preserve LICENSE, NOTICE, attribution, and notices for bundled components; mark modified source files. |
| Apache APISIX | Base image for `app/gateway` | Apache-2.0 with subcomponent notices | Preserve LICENSE, NOTICE, and bundled subcomponent notices. |
| etcd | Runtime service | Apache-2.0 | Preserve license and notices; mark modified source files. |
| Prometheus and node_exporter | Runtime services | Apache-2.0 | Preserve licenses and notices; mark modified source files. |
| pgbouncer_exporter | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| Grafana | Runtime service | AGPL-3.0-only | If modified and offered over a network, prominently offer corresponding source to users; preserve AGPL notices. |
| Redis 8 | Runtime service | Choice of AGPL-3.0, SSPL-1.0, or RSALv2 | Used here under AGPL-3.0; provide corresponding source for modifications used over a network. |
| PostgreSQL and pgvector | Runtime services | PostgreSQL License | Preserve copyright and permission notices in distributions. |
| PgBouncer and the edoburu image | Runtime service | ISC; image build files are MIT | Preserve copyright and permission notices in distributions. |
| JuiceFS, modified fork | `ghcr.io/highclaws-com/juicefs-fork`; base image for `app/sandbox_bkup` | Apache-2.0 | Preserve license and notices; mark modified source files. |
| SeaweedFS | Runtime service | Apache-2.0 | Preserve license, copyright, and NOTICE content; mark modified files. |
| Smallstep step-ca and step-cli | Runtime service and copied binaries | Apache-2.0 | Preserve license and notices; mark modified source files. |
| Collabora Online | `collabora/code` runtime service | MPL-2.0 | Make source of modified MPL-covered files available and preserve notices. Unmodified operation as a separate service does not relicense HighClaws. |
| CLIProxyAPI | `model_pool` runtime service | MIT | Preserve the MIT copyright and permission notice. |
| Magpie | Optional `model_oauth` runtime services | MIT | Preserve the MIT copyright and permission notice. |
| Smokescreen | Compiled in `app/smokescreen` | MIT | Preserve the MIT copyright and permission notice. |
| GOST | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| pgweb | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| docker-autoheal | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| rq-dashboard-fast | Runtime service, installed at startup | MIT | Preserve the MIT copyright and permission notice. |
| Caddy | Billing-side runtime service | Apache-2.0 | Preserve license and notices; separately audit bundled plugins if any are added. |
| Portainer CE | Optional runtime service | Zlib | Preserve the notice in source distributions and do not misrepresent origin or modified versions. |
| acme.sh | Runtime service | GPL-3.0-or-later | If distributing the image or modified program, preserve notices and provide corresponding source under GPLv3 or later. |
| LinuxServer WireGuard image | Runtime service | Image aggregation; WireGuard tools are GPL-2.0 and image build files are GPL-3.0 | Preserve image-provided notices and provide corresponding source where the selected component licenses require it upon distribution. |
| sing-box | Installed on virtualization hosts by `scripts/pve_singbox.sh` | GPL-3.0-or-later, with an added restriction on using its name | If distributing it, provide corresponding source. Do not use its name for, or imply its association with, derivative works. |
| Node.js, Python, Go, Rust, Debian, Alpine, Docker CLI, curl, and uv | Build and runtime bases and tools | Multiple permissive and copyleft licenses | Container redistribution must retain the license material shipped by each image and all installed OS packages. Do not strip `/usr/share/licenses`, `/usr/share/doc`, or equivalent notice directories without reproducing required notices elsewhere. |
| FFmpeg, Debian package | Installed in `app/file_api` | GPL-2.0-or-later as built by Debian | Preserve notices and provide corresponding source when distributing the image. |

## Cloud browser

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| Neko | Base image for `app/web_browser` | Apache-2.0 | Preserve copyright, license, and any NOTICE content. Mark modified source files. |
| Camouwolf | Chromium browser in `app/web_browser`, excluding the bundled fonts | BSD-3-Clause | Reproduce the copyright, license conditions and disclaimer. Do not imply endorsement. |
| Camouwolf launcher, CamouCore, and their Python dependencies | Browser startup configuration in `app/web_browser` | MIT; Playwright is Apache-2.0 | Preserve the copyright, permission, and NOTICE files installed with each package. |
| Chromium and its dependencies | Browser image | BSD-style and multiple component licenses | Preserve Chromium's bundled credits and component notices. |
| Noto, Carlito, and Caladea fonts | Debian packages in `app/web_browser` | OFL-1.1; Caladea is Apache-2.0 | Preserve the font licenses; do not sell the fonts by themselves. |

## Sandbox image and model proxy

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| Hermes Agent, modified fork | Submodule `app/sandbox_env_default/hermes/fork` | MIT; bundled skills and plugins carry their own license files | Preserve the MIT notice and the license files of bundled skills and plugins. |
| NaoNao plugin | Submodule `app/sandbox_env_default/hermes/plugins/naonao` | MIT | Preserve the MIT copyright and permission notice. |
| agent-browser, modified fork | Submodule `app/sandbox_env_default/browser-cli` | Apache-2.0; includes axe-core under MPL-2.0 | Preserve its LICENSE and third-party notices, including axe-core notices; mark modified source files. |
| clawshell, modified fork | Submodule `app/sandbox_model_proxy/clawshell` | Apache-2.0 | Preserve its LICENSE and notices; mark modified source files. |
| Buzz CLI | Compiled in `app/sandbox_env_default/Dockerfile` | Apache-2.0 | Preserve the upstream LICENSE (installed at `/usr/share/licenses/buzz-cli/LICENSE`) and attribution notices; mark modified source files. |
| cloudflared | Installed in the sandbox image | Apache-2.0 | Preserve license and notices. |
| Bitwarden CLI | Installed in the sandbox image | GPL-3.0, except code upstream marks as under the Bitwarden License | Preserve notices and provide corresponding source when distributing the image. Do not use Bitwarden trademarks. |

## Search engine

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| PyMuPDF, PyMuPDF4LLM, and PyMuPDF Layout | Document parsing in `app/search_engine` | Choice of AGPL-3.0 or Artifex Commercial License | Used here under AGPL-3.0; offer corresponding source to network users. |
| MarkItDown | Document parsing in `app/search_engine` | MIT | Preserve the MIT copyright and permission notice. |
| ONNX Runtime and Tokenizers | Embedding in `app/search_engine` | MIT; Tokenizers is Apache-2.0 | Preserve license and notices. |
| Granite Embedding 97M Multilingual R2 | Model files downloaded into the `app/search_engine` image | Apache-2.0 | Preserve license and attribution. |
| Tantivy and jieba-rs | Compiled in `app/search_engine/tantivy_wrapper` | MIT | Preserve the MIT copyright and permission notices. |

## CLI and desktop app

The source in the `cli` submodule is MIT-licensed. Its release archives also
contain or download the following.

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| sing-box and other SagerNet libraries | Linked into `hc-proxy` from `cli/proxy-helper` | GPL-3.0-or-later, with an added restriction on using the sing-box name | The `hc-proxy` binary as a whole is under GPL-3.0-or-later. Ship the GPL text and provide corresponding source with each release. |
| wireguard-go and go-socks5 | Linked into `hc-proxy` | MIT | Preserve the MIT copyright and permission notices. |
| yamux | Linked into `hc-proxy` | MPL-2.0 | Make source of modified MPL-covered files available. |
| Fyne and systray | Linked into `hc-gui` from `cli/gui` | BSD-3-Clause and Apache-2.0 | Preserve license and notices. |
| Ayatana AppIndicator and dbusmenu libraries | Shared libraries copied into the Linux archives | LGPL | Ship the license text, provide the library source, and keep the libraries replaceable. |
| Bun runtime | Embedded in the compiled `hc` binary | MIT; includes JavaScriptCore under LGPL-2.0 | Preserve notices, including those for JavaScriptCore. |
| rclone and cloudflared | Downloaded on first use | MIT; cloudflared is Apache-2.0 | Not redistributed. |

## Web interfaces

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| Vue, PrimeVue 4, PrimeIcons 7, Tailwind CSS, i18next, three.js, and Chart.js | `app/ui_*` | MIT | Preserve the MIT copyright and permission notices. |
| DOMPurify | `app/ui_file_browser` and `app/sandbox_env_default/home-ui-default` | Choice of MPL-2.0 or Apache-2.0 | Preserve license and notices. |
| CookieConsent | Loaded from a CDN by `app/ui_landing` | MIT | Preserve the MIT copyright and permission notice. |
| Inter font | `app/ui_*/src/assets/fonts` | OFL-1.1 | Ship the copyright notice and OFL text with the font files. |

## Software that is not open source

This component is not covered by an open-source license. Anyone who builds,
runs, or redistributes a copy must accept and comply with the vendor's terms.

| Component | Repository usage | Terms |
| --- | --- | --- |
| 1Password CLI | Downloaded by a sandbox on first use | 1Password terms |

## Application dependencies

JavaScript, Python, Go, and Rust dependencies are enumerated in the dependency
manifests and lockfiles throughout the repository. Most use MIT, ISC, BSD, or
Apache-2.0 licenses. Direct and notable dependencies with copyleft terms are:

- LGPL: psycopg, pycdlib, and python-telegram-bot
- MPL-2.0: certifi, pathspec, tqdm (in part), and Lightning CSS (build tool)

The lockfiles are not a complete notice bundle.

## Authoritative project links

- acme.sh: <https://github.com/acmesh-official/acme.sh>
- agent-browser: <https://github.com/vercel-labs/agent-browser>
- Apache APISIX: <https://github.com/apache/apisix>
- Apache Guacamole: <https://guacamole.apache.org/>
- Bitwarden clients: <https://github.com/bitwarden/clients>
- Buzz: <https://github.com/block/buzz>
- CamouCore: <https://github.com/CamouBrowser/camoucore>
- Camouwolf: <https://github.com/CamouBrowser/camouwolf>
- CLIProxyAPI: <https://github.com/router-for-me/CLIProxyAPI>
- cloudflared: <https://github.com/cloudflare/cloudflared>
- Collabora Online: <https://github.com/CollaboraOnline/online>
- Fyne: <https://github.com/fyne-io/fyne>
- Grafana: <https://github.com/grafana/grafana>
- Granite Embedding: <https://huggingface.co/ibm-granite/granite-embedding-97m-multilingual-r2>
- Hermes Agent: <https://github.com/NousResearch/hermes-agent>
- Inter: <https://github.com/rsms/inter>
- JuiceFS: <https://github.com/juicedata/juicefs>
- Magpie: <https://github.com/yetone/magpie>
- MarkItDown: <https://github.com/microsoft/markitdown>
- Neko: <https://github.com/m1k1o/neko>
- Prometheus: <https://github.com/prometheus/prometheus>
- PyMuPDF4LLM: <https://github.com/pymupdf/pymupdf4llm>
- Redis: <https://github.com/redis/redis>
- SeaweedFS: <https://github.com/seaweedfs/seaweedfs>
- sing-box: <https://github.com/SagerNet/sing-box>
- Smallstep certificates: <https://github.com/smallstep/certificates>
- Smokescreen: <https://github.com/stripe/smokescreen>
- Tantivy: <https://github.com/quickwit-oss/tantivy>

## Inter font license

```text
Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)

This Font Software is licensed under the SIL Open Font License, Version 1.1.
This license is copied below, and is also available with a FAQ at:
http://scripts.sil.org/OFL

-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION AND CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
```
