# Third-Party Software Notices

This inventory covers the principal software directly referenced by the
repository's Dockerfiles and deployment manifests as reviewed on
2026-09-20. Package lockfiles and container base images contain additional
transitive components under their own licenses. Before distributing a
release, generate and ship version-specific notices from the exact built
artifacts; this file is not a substitute for those notices or legal advice.

## Release blocker

`app/web_browser/Dockerfile` copies the compiled CloakBrowser Chromium binary
from `cloakhq/cloakbrowser` into a HighClaws image. CloakBrowser wrapper code
is MIT-licensed, but the compiled binary is governed by the proprietary
CloakBrowser Binary License. Version 1.3 prohibits redistribution, bundling,
and hosted browser access for third parties without a separate OEM/SaaS
license. Publishing the current HighClaws web-browser image or offering it
to customers therefore requires a written OEM/SaaS license from CloakHQ, or
replacement of the binary with software whose license permits that use.

## Principal components

| Component | Repository usage | License identified | Principal requirement |
| --- | --- | --- | --- |
| Apache Guacamole 1.6.0 and guacd | Base image and copied files in `app/sandbox_mgr`; runtime image in `sandbox_server.yml` | Apache-2.0, with bundled third-party notices | Preserve LICENSE, NOTICE, attribution, and notices for bundled components; mark modified source files. |
| Neko 3.0.10 | Base image for `app/web_browser` | Apache-2.0 | Preserve copyright, license, and any NOTICE content; mark modified source files. |
| CloakBrowser wrapper | Source project associated with the browser image | MIT | Preserve the MIT copyright and permission notice when distributing the wrapper or substantial portions. |
| CloakBrowser compiled Chromium | Copied into `app/web_browser` | Proprietary Binary License 1.3 | No redistribution or customer-facing hosted use without a separate OEM/SaaS agreement. This is not open-source software. |
| Chromium and ungoogled-chromium components | Included inside the CloakBrowser binary and browser images | BSD-style and multiple component licenses | Preserve Chromium's bundled credits and component notices supplied with the binary. These upstream rights do not override CloakHQ's restrictions on its binary. |
| Collabora Online 25.04 | `collabora/code` runtime service | MPL-2.0 | Make source of modified MPL-covered files available and preserve notices. Unmodified operation as a separate service does not relicense HighClaws. |
| Grafana 11.6 | Runtime service | AGPL-3.0-only | If modified and offered over a network, prominently offer corresponding source to users; preserve AGPL notices. |
| Redis 8.8 | Runtime service | Redis 8 source is offered under AGPL-3.0, SSPL-1.0, or RSALv2 choices | Select and comply with one offered license for the deployed version. AGPL is the compatible open-source choice for this project; provide corresponding source for modifications used over a network. |
| acme.sh 3.1.4 | Runtime service | GPL-3.0-or-later | If distributing the image or modified program, preserve notices and provide corresponding source under GPLv3 or later. |
| LinuxServer WireGuard image | Runtime service | Image aggregation; WireGuard and image build materials include GPL-2.0/GPL-3.0 components | Preserve image-provided notices and provide corresponding source where the selected component licenses require it upon distribution. |
| JuiceFS fork | HighClaws image and base image | Upstream Apache-2.0; fork status must be checked | Preserve Apache notices. Publish the fork source and its modifications if the distributed image is represented as an open-source fork. |
| SeaweedFS | Runtime service | Apache-2.0 | Preserve license, copyright, and NOTICE content; mark modified files. |
| Apache APISIX 3.18 | Gateway base image | Apache-2.0 with subcomponent notices | Preserve LICENSE, NOTICE, and bundled subcomponent notices. |
| etcd 3.5 | Runtime service | Apache-2.0 | Preserve license and notices; mark modified source files. |
| Prometheus, node_exporter, and pgbouncer_exporter | Runtime services | Apache-2.0 | Preserve licenses and notices; mark modified source files. |
| Smallstep step-ca and step-cli | Runtime and copied binaries | Apache-2.0 | Preserve license and notices; mark modified source files. |
| GOST | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| pgweb | Runtime service | MIT | Preserve the MIT copyright and permission notice. |
| Portainer CE | Optional runtime service | zlib License | Preserve the notice in source distributions and do not misrepresent origin or modified versions. |
| PostgreSQL, pgvector, and PgBouncer | Runtime services | PostgreSQL License; PgBouncer uses a permissive ISC-style license | Preserve copyright and permission notices in distributions. |
| Caddy | Billing-side runtime service | Apache-2.0 | Preserve license and notices; separately audit bundled plugins if any are added. |
| Node.js, Python, Debian, Alpine, Rust, Docker CLI, curl, and uv images | Build and runtime bases/tools | Multiple permissive and copyleft licenses | Container redistribution must retain the license material shipped by each image and all installed OS packages. Do not strip `/usr/share/licenses`, `/usr/share/doc`, or equivalent notice directories without reproducing required notices elsewhere. |
| agent-browser code under `app/sandbox_env_default/browser-cli` | Vendored source tree | Apache-2.0 | Preserve its LICENSE and third-party notices, including axe-core notices; mark modified source files. |
| clawshell under `app/sandbox_model_proxy/clawshell` | Vendored source tree | Apache-2.0 | Preserve its LICENSE and notices; mark modified source files. |

## Unverified images

The following references do not expose enough authoritative licensing
information in this repository and must be verified before production use or
redistribution:

- `eceasy/cli-proxy-api:latest`
- `ghcr.io/highclaws-com/juicefs-fork:latest`, including the exact upstream
  revision and all fork modifications
- `chrislusf/seaweedfs`, `gogost/gost`, and other unpinned `latest` images,
  whose exact license payload can change with the resolved image
- all `ghcr.io/highclaws-com/*` release images, which must include the license
  and notice set corresponding to the exact source revision used to build them

Do not publish images whose license cannot be established from an immutable
digest and retained license materials.

## Application dependencies

JavaScript, Python, Go, and Rust dependencies are enumerated in
`package-lock.json`, `pnpm-lock.yaml`, `pyproject.toml`, `requirements.txt`,
`go.sum`, and `Cargo.lock` files throughout the repository. Most identified
JavaScript dependencies use MIT, ISC, BSD, or Apache-2.0 licenses, but the
lockfiles are not a complete notice bundle.

For every production release:

1. Resolve dependencies from the committed lockfiles.
2. Generate a software bill of materials and license report from the built
   frontend bundles, binaries, Python environments, and final container
   layers.
3. Include complete MIT, BSD, ISC, Apache NOTICE, MPL, GPL, AGPL, font, icon,
   and asset attributions required by those exact versions.
4. Preserve existing embedded notices, including
   `app/sandbox_env_default/browser-cli/cli/src/native/a11y/LICENSE-axe-core.txt`
   and `LICENSE-axe-core-THIRD-PARTY.txt`.
5. Make the corresponding HighClaws source revision available at no charge to
   all remote users, including build and installation scripts required by
   AGPL-3.0 section 13.

## Authoritative project links

- Apache Guacamole: <https://guacamole.apache.org/>
- Neko: <https://github.com/m1k1o/neko>
- CloakBrowser: <https://github.com/CloakHQ/CloakBrowser>
- Collabora Online: <https://github.com/CollaboraOnline/online>
- Grafana: <https://github.com/grafana/grafana>
- SeaweedFS: <https://github.com/seaweedfs/seaweedfs>
- Apache APISIX: <https://github.com/apache/apisix>
- Prometheus: <https://github.com/prometheus/prometheus>
- Smallstep certificates: <https://github.com/smallstep/certificates>
