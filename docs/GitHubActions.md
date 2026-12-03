# GitHub Actions setup

## Ask a model from an issue or pull request

1. Open the **source repository** on GitHub. Under **Settings → Actions → General**, enable GitHub Actions. To let a model open a pull request from an issue, select **Allow GitHub Actions to create and approve pull requests** under **Workflow permissions** and save. Each job already requests the token permissions it needs.
2. Open **Settings → Secrets and variables → Actions**. On the **Variables** tab, click **New repository variable** for each variable below. On the **Secrets** tab, click **New repository secret** for the key.

| Name | Where | What to enter |
| --- | --- | --- |
| `MODEL_API_BASE_URL` | Variables | Your provider’s OpenAI-compatible API base URL, for example `https://gateway.example.com/v1`. |
| `MODEL_ALIASES` | Secrets | Enter a JSON object such as `{"model-a":"private-id-a","model-b":"private-id-b"}`. Its keys are the allowed mention names, e.g. `@model-a`. |
| `MODEL_API_KEY` | Secrets | The API key for that endpoint. GitHub supplies the separate `GITHUB_TOKEN` automatically. |

### Test with a reply first

Create an issue titled **Test model reply**. After opening it, add a **new comment** like the one below. Replace `model-a` with your configured alias, keeping the `@` and the space after the name.

```text
@model-a reply with “It works.”
```

Look for the reply on the issue. To watch the run, open **Actions → Model requests**. GitHub starts it for new comments from repository owners, organization members, and collaborators. The workflow must be present on the default branch. If the model step is skipped, check the commenter’s role and the spelling and case of the alias.

### Request a change or a discussion

- **From an issue**, comment `@model-a fix the typo described above and open a PR`. If the model changes a file on issue #17, the workflow creates `issue-17` and opens a PR into the default branch. Ask for follow-up edits on that PR.
- **From a PR**, comment `@model-a fix this typo` in **Conversation** or on a line under **Files changed**. The reply appears where you asked. Edits go to the PR branch. The workflow blocks pushes to forks and to `deploy`.
- **For a read-only discussion**, put the command and model aliases on the first line, then your question on the next. Each listed model reviews independently. The first model also summarizes each round.

```text
discuss-until-convergence model-a model-b
What would you simplify in this PR?
```

## Publish images, CDN assets, and the notice worker

These workflows run on pushes. You can test model replies on an issue before configuring any deployment credentials.

| Workflow | GitHub setup | When to check the Actions tab |
| --- | --- | --- |
| [Publish images](../.github/workflows/publish-images.yml) | Add `CONFIG_ENV` as a repository **secret** containing the full contents of `secrets/config.env`. Set `IMAGE_PREFIX` for your GitHub Container Registry namespace. For an existing package, give this repository write access under the package’s **Settings → Manage Actions access**. | After a push to `deploy` that changes an image-producing module. |
| [Publish CDN assets](../.github/workflows/publish-cdn.yml) | Uses the same `CONFIG_ENV`. Set up the destination Pages repositories and add `CDN_REPO_TOKEN` to the source repository by following the [CDN setup](CDN.md). | After a push to `test` or `deploy`, or a tag push. A push to `test` publishes all UI assets. |
| [Deploy notice worker](../.github/workflows/deploy-notice-worker.yml) | Include `CF_ACCOUNT_ID` and `CF_DNS_API_TOKEN` in `CONFIG_ENV`. Set up the token permissions and Worker routes using the [Cloudflare guide](Cloudflare.md). | On a `deploy` or tag push that includes a notice update. The Worker waits for the CDN to serve that version of the notice page. |

To verify deployment, open the run for the commit you intended to release and expand its build or deploy step. A model reply or a read-only discussion is independent of these push-triggered workflows.
