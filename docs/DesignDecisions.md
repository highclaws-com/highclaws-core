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
