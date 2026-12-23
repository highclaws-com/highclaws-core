<p align="center">
  <img src="assets/apple-touch-icon-rmbkgd.png" alt="HighClaws" width="72" />
</p>

<h1 align="center">HighClaws</h1>

<p align="center">🎄 🎁 🦌 🎅 ⛄ 🎁 🎄</p>

<p align="center">
  <strong>
    Lean, open-source AI sandboxes on bare metal or a spare PC. Host for
    friends or customers, billing included.
  </strong>
</p>

<p align="center">
  <a href="https://highclaws.com">🚀 Try HighClaws</a> ·
  <a href="#setup">🏠 Self-Host</a> ·
  <a href="https://github.com/highclaws-com/cli">💻 Desktop &amp; CLI</a> ·
  <a href="https://github.com/highclaws-com/tutorial">📖 Tutorials</a> ·
  <a href="https://discord.gg/PqVmGkjsqA"><img
    src="assets/readme-discord.svg" alt="" height="14" align="absmiddle"
  /> Discord</a>
</p>

<table>
  <tr>
    <td width="45%" align="center" valign="top">
      <img
        src="assets/readme-console.png"
        alt="Console listing two sandboxes, one expanded to show its resources"
      />
      <br />
      <b>Powerful 24/7 sandbox for agents and services</b>
    </td>
    <td width="55%" colspan="2" align="center" valign="top">
      <img
        src="assets/readme-files.png"
        alt="File browser listing Word, PowerPoint, Excel, PDF, and video files"
      />
      <br />
      <b>Built-in file browser with rsync and WebDAV</b>
    </td>
  </tr>
  <tr>
    <td width="65%" colspan="2" align="center" valign="top">
      <img
        src="assets/readme-home.webp"
        alt="Home Page chat where the assistant replies with a packing list"
      />
      <br />
      <b>Ask your assistant to redesign your sandbox home page, live</b>
    </td>
    <td width="35%" align="center" valign="top">
      <img
        src="assets/readme-browser.webp"
        alt="Home Page browser panel showing a Wikipedia article on sundials"
      />
      <br />
      <b>Live WebRTC stealth browser shared with agents</b>
    </td>
  </tr>
</table>

<!-- Video placeholder: add a walkthrough video here once published. -->

## About

HighClaws is a small open-source project with a manageable codebase by design.
It gives you a 24/7 AI assistant in its own sandbox, running on bare metal or
just a spare PC. We try to keep it simple enough for anyone to host
single-handedly. Then you can share it with your friends, or even host for
customers, with billing included.

## Features

- Powerful 24/7 sandboxes on boring classic VMs, easy to maintain even solo
  and part-time
- Familiar and simple Proxmox interface, mature and secure KVM isolation
- Multi-tenant hosting with quotas and Stripe billing
- Scale by adding bare metal or even your own PC, cheaper without a VPS layer
- Powered by [Hermes Agent](https://github.com/NousResearch/hermes-agent) and
  its huge worldwide community, yet [swappable for another harness](
  https://github.com/highclaws-com/service-sandbox-env-default)
- No model lock-in, bring your ChatGPT or Grok subscription, or any
  OpenAI-compatible endpoint
- Automatic backups of agents, full worktrees, and Postgres databases, one-click
  backups of browser logins
- Control local devices from your sandboxes over a
  [private tunnel](https://github.com/highclaws-com/cli), with remote desktop in
  your web browser

## What does it mean for you?

- If you are a user (who may not be technical)
  - **Easy to use**, with a clean interface: a few clicks in your web browser,
    then chat in familiar apps
  - **No lock-in**, embrace the most cost-effective models on the market
  - **Less pricey and resource-efficient** without a VPS layer, yet truly 24/7,
    with no behind-the-scenes sandbox hibernation
  - **Away from companies you distrust**. Connect your sandbox to
    [Buzz](https://github.com/block/buzz) and your local AI models. Guess what?
    Your 24/7 AI channel is now full-stack open source
  - **Grassroots AI**, hosted by people you already trust, like friends or your
    local community
  - **More freedom for your agents**: long-running programs, serving a website,
    binding your own domain, all welcome
- If you are technical (and want to host it)
  - **You can rent out sandboxes like a landlord**, with billing built in
  - **Small and modular codebase**, so you can understand what you host
  - **Mature technologies and reviewed code** with less attack surface, so it is
    less technically challenging to host
  - **Minimal IaaS/SaaS dependencies**: you mainly pay for host servers, then
    Cloudflare R2 and an email-sending service, which further cuts down costs
  - **Free from constant upkeep** of local harnesses: test end to end, then pin
    everything down, no moving parts
  - **Free from system cleanup**: easily delete, recreate, and scale up
    sandboxes, securely isolated from your local host

## Setup
```sh
git submodule update --init --recursive
```

Copy and fill in `./secrets` from `./templates`.

### Test Locally (Quick Start)

Run the central services and one sandbox on this machine:
```sh
./scripts/bootstrap.sh setup
./scripts/bootstrap.sh --prebuild-local-sandbox
./scripts/bootstrap.sh --provision-local-sandbox
```
Then run the printed `update_local_hosts.sh` command on your browser host,
and log in with the printed test user.
See `./scripts/bootstrap.sh --help` for other actions.

### Host in Production

> Software is cheap now. Compute and hosting aren't.\
> Affordable to host. Cheaper for users.

See [docs/Bootstrap.md](docs/Bootstrap.md).

## Links

- <img src="assets/readme-discord.svg" alt="" height="14" align="absmiddle" />
  [Discord Server](https://discord.gg/PqVmGkjsqA)
- 📖 [User Tutorials](https://github.com/highclaws-com/tutorial)
- 🤝 [Contributing](CONTRIBUTING.md)
- 🔧 [Developer Docs](docs/)

## Acknowledgments

Built with gratitude on [the open-source projects and people](ACKNOWLEDGMENTS.md).
