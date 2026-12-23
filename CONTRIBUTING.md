# Contributing

Please follow these rules when you open a PR.

- **Keep it small.** One person must be able to understand and host all of it.
  For example, do not add Kubernetes as a second way to deploy.
- **Keep it simple for users.** Do not add MCP servers or other integrations to
  the UI. There are too many to search and pick from by hand, and terms like
  MCP or CLI are one more thing to learn for people who are not technical.
  Users ask their agent instead, e.g. "Connect to my Notion", and it sets up
  what it needs. We plan to add a general AddOn Hub for this later.
- **Keep running costs low.** In general, rely on as few SaaS, PaaS, and IaaS
  services as you can. For example, prefer the Grafana we already host over a
  paid monitoring service.
- **Fix the cause, not the symptom.** For example, if the backend returns the
  wrong plan name, fix the backend instead of correcting the name in the UI.
- **Use what exists before writing your own.** Refactoring or reducing code is
  better than shipping more features. For example, before writing workflow code,
  check whether the OpenCode GitHub Action already does it.
- **Record breaking changes to sandbox APIs.** For example, if you rename
  `/mgr/api/v1/guacamole`, older sandboxes still use the old path, so add an
  entry to `app/ui_console/src/breakingChanges.json`. Please keep the sandbox
  interface and the sandbox manager API (`app/sandbox_mgr`) stable, so this is
  rarely needed.
- **AI contributions are welcome.** They must follow [AGENTS.md](AGENTS.md).
  Break the work into small PRs, so each one takes little effort for a human to
  review. For example, send a new backend API and the UI page that uses it as
  two PRs.

See [Design Decisions](docs/DesignDecisions.md) for the reasoning behind past
choices.
