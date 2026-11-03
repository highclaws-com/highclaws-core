# Google Cloud Free Trial (Example)

Swarm nodes run on any cloud with VMs. This is one example: a Google Cloud
free-trial account that provides the service account key for swarm nodes.

## Create the Account

Register a Gmail account. Registering through the Google mobile app may let
you skip phone verification.

Sign in to Google Cloud and add a payment card to receive the $300
free-trial credit.

## Enable Compute Engine

Open the navigation menu (top left) -> **Compute Engine** ->
**VM instances**, and click **Enable** for the Compute Engine API.

## Allow Service Account Keys

Creating a JSON key may fail because of the organization policy
`iam.disableServiceAccountKeyCreation`. To lift it:

* In the resource selector (top left), switch from the project to its
  organization.
* Open **IAM & Admin** -> **IAM**, click the pencil icon on your account, and
  add the role **Organization Policy Administrator**.
* Still at the organization level, open **IAM & Admin** ->
  **Organization Policies** and search for `ServiceAccountKey`.
* For both matching policies (including the legacy one), click **Edit** ->
  **Override parent's policy**, set **Enforcement** to **Off**, and click
  **Set Policy**.

## Create the Service Account Key

Switch the resource selector back to the project. Open **IAM & Admin** ->
**Service Accounts**, choose the default Compute Engine service account
(`<project-number>-compute@developer.gserviceaccount.com`) -> **Actions** ->
**Manage keys** -> **Add key** -> **Create new key** -> **JSON**. Save the
downloaded file as `secrets/provision/gce_service_account.json`.

## Grant Roles to the Service Account

Open **IAM & Admin** -> **IAM** -> **Grant access**. In **New principals**,
enter the service account email (`client_email` in the JSON key). Add the
role **Compute Admin**, then click **Add another role** and add
**Service Account User**. Click **Save**.

Without these roles, provisioning fails with errors such as
`Required 'compute.zones.list' permission`.

## (Optional) Vertex AI API Key

No service in this repository uses it; skip this unless you need Gemini
models elsewhere.

At the organization level, turn off the API key creation policy the same
way (search for `ApiKeyCreation`). Then open the navigation menu ->
**Agent Platform** -> **Agent Studio (Vertex AI)** -> **Get API keys**,
click **Enable API** at the top, and click **Create API key**. If the page
shows "API Keys are Disallowed", the API key creation policy is still
enforced.
