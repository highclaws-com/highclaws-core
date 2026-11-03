# Google Cloud Compute Engine

How to prepare a Google Cloud project for swarm nodes (a service account key
for Compute Engine) and, optionally, a Vertex AI API key for Gemini models.

1. **Create a Google account.** Register a Gmail account. Registering through
   the Google mobile app may allow you to skip phone verification.
2. **Activate the free trial.** Sign in to Google Cloud and add a payment card
   to receive the $300 free trial credit.
3. **Enable the Compute Engine API.** Open the navigation menu (top left) ->
   **Compute Engine** -> **VM instances**, and click **Enable** for the
   Compute Engine API.
4. **Allow service account key creation.** By default, the organization policy
   `iam.disableServiceAccountKeyCreation` blocks creating JSON keys under
   **IAM & Admin** -> **Service Accounts** -> **Actions** -> **Manage keys**.
   To lift it:
   1. In the resource selector (top left), switch from the project to its
      organization.
   2. Open **IAM & Admin** -> **IAM**, click the pencil icon on your account,
      and add the role **Organization Policy Administrator**.
   3. Still at the organization level, open **IAM & Admin** ->
      **Organization Policies** and search for `ServiceAccountKey`.
   4. For both matching policies (including the legacy one), click **Edit** ->
      **Override parent's policy**, set **Enforcement** to **Off**, and click
      **Set Policy**.
   5. Repeat the same for the API key creation policy (search for
      `ApiKeyCreation`), which the Vertex AI API key needs.
5. **Create the service account key.** Switch the resource selector back to
   the project. Open **IAM & Admin** -> **Service Accounts**, choose the
   default Compute Engine service account
   (`<project-number>-compute@developer.gserviceaccount.com`) ->
   **Actions** -> **Manage keys** -> **Add key** -> **Create new key** ->
   **JSON**. Save the downloaded file as
   `secrets/provision/gce_service_account.json`.
6. **Grant roles to the service account.** Open **IAM & Admin** -> **IAM** ->
   **Grant access**. In **New principals**, enter the service account email
   (`client_email` in the JSON key). Add the role **Compute Admin**, then
   click **Add another role** and add **Service Account User**. Click **Save**.
   Without these roles, provisioning fails with errors such as
   `Required 'compute.zones.list' permission`.
7. **(Optional) Create a Vertex AI API key.** No service in this repository
   uses it; skip this step unless you need Gemini models elsewhere.
   Open the navigation menu ->
   **Agent Platform** -> **Agent Studio (Vertex AI)** -> **Get API keys**,
   and click **Enable API** at the top. Then click **Create API key** to get a
   `GOOGLE_API_KEY` for Gemini models. If the page shows "API Keys are
   Disallowed", the API key creation policy is still enforced.
