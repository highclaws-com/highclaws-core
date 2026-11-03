# CDN Setup

The `publish-cdn` workflow publishes built UI assets to public GitHub
repositories. GitHub Pages serves them through EdgeOne at
`https://assets.highclaws.com`.

Each build lives at `/<repo>/sha-<12-character-commit>/`, with the
contents of `dist` inside that directory. A source `deploy` push retains
`CDN_KEEP_BUILDS` (100) builds per repository: its current build and the 99
most recently published others.
Source `test` pushes and tag pushes publish without pruning, so the directory
count can exceed 100 until the next `deploy` push. Existing commit directories
are not overwritten on reruns or when the same commit reaches `deploy`.

## Required setup

1. For each source app matching `app/ui_*`, create a public CDN repository
   using this naming convention:

   ```text
   app/ui_<name> -> highclaws-com/cdn-ui-<name>
   ```

   Initialize each repository with a `deploy` branch. In **Settings → Pages**,
   select **Deploy from a branch**, branch **deploy**, folder **/ (root)**.

2. Open the
   [prefilled fine-grained token form](https://github.com/settings/personal-access-tokens/new?name=CDN+publisher&description=Push+UI+dist+to+CDN+repositories&target_name=highclaws-com&contents=write).

   In **Repository access**:

   - Select **Only select repositories**.
   - Select every `cdn-ui-*` repository used by the publish workflow.

   When adding another `app/ui_*`, edit the existing token and select its new
   `cdn-ui-*` repository. The existing repository secret does not need to
   change.

   Then scroll down to **Permissions** and select:

   ```text
   Repository permissions
   -> Add permissions
   -> Contents
   -> Read and write
   ```

   Confirm that the resource owner is `highclaws-com`, then generate the
   token.

   If the organization requires approval, approve the token before using it.

3. Open the private `highclaws-core` source repository and add the token as a
   repository-level Actions secret:

   ```text
   Settings
   -> Secrets and variables
   -> Actions
   -> Secrets
   -> Repository secrets
   -> New repository secret
   ```

   Use:

   ```text
   Name:  CDN_REPO_TOKEN
   Value: github_pat_...
   ```

   Click **Add secret**. Do not add it under Environments or Organization
   secrets, and do not add it as an Actions variable.

4. Allow the token to push to each CDN repository's `deploy` branch.
   The workflow uses ordinary commits and pushes, not tags or force pushes.

5. Ensure GitHub Actions is enabled in the private source repository.

6. Serve `assets.highclaws.com` through EdgeOne with HTTPS origin
   `highclaws-com.github.io` and origin Host header
   `highclaws-com.github.io`. Set the node cache TTL to one hour.

7. Push the `deploy` or `test` branch, or a tag, to run the workflow.

No npm token or npm organization configuration is needed.
