# CDN Setup

The `publish-jsdelivr` workflow publishes built UI assets to public GitHub
repositories for jsDelivr.

## Required setup

1. Create this public GitHub repository:

   ```text
   highclaws-com/cdn-ui-landing
   ```

   It can be empty.

2. Open the
   [prefilled fine-grained token form](https://github.com/settings/personal-access-tokens/new?name=CDN+publisher&description=Push+UI+dist+to+cdn-ui-landing&target_name=highclaws-com&contents=write).

   In **Repository access**:

   - Select **Only select repositories**.
   - Select `cdn-ui-landing`.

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

4. Ensure `cdn-ui-landing` has no branch or tag rules that block force pushes
   to:

   ```text
   deploy
   sha-*
   v*
   ```

5. Ensure GitHub Actions is enabled in the private source repository.

6. Push the `deploy` branch or a tag such as `v1.2.3` to run the workflow.

No npm token, npm organization configuration, or jsDelivr account is needed.
