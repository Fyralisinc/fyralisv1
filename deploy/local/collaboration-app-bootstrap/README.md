# Optional first-time app slots

`slots.yaml` contains only two empty Secrets for the guided Slack and Jira app
forms. It is included only by this optional bootstrap overlay, never by the base Kustomization. It contains no app IDs, tokens,
provider endpoints, Google domain configuration or customer credentials.

For a **new** deployment, an authorized deployment administrator can use a create-only operation:

```sh
kubectl create -f deploy/local/collaboration-app-bootstrap/slots.yaml
```

Never use `apply`, replace or delete to force this bootstrap over existing Secrets. If either slot
already exists, retain it and resolve the already-existing result without overwriting app data.
The UI fills the `credential` key only after an authenticated operator explicitly saves that app.
Optional directory projections permit startup while the slot or key is absent and receive later
Secret updates; file `subPath` mounts do not receive those updates.

Only onboarding receives PATCH authority for these exact names in `local-qualification`.
Poll mounts the same bundles read-only and has no PATCH grant for them. Raw, Evidence and webhook
receive neither bundle. Existing Slack signing-secret ownership is unchanged.

For Helm, configure `sourceOnboarding.credentialSecrets` and
`roles.pollBackfill.runtime.credentialSecrets` with `directoryMount: true`,
`optional: true`, `key: credential`, and each runtime's expected directory path. Onboarding's
writable entries also require an approved exact API-server host CIDR through
`sourceOnboarding.apiServerNetwork` (`/32` or `/128`, HTTPS port 443). Poll entries use
`writable: false`. Provider HTTPS egress remains controlled by the existing `providerNetwork`;
this is distinct from Kubernetes API egress. Do not use a broad network CIDR or enable unrelated
provider features to gain Secret access. Existing Notion/Miro API network settings are preserved.

An approved Google key profile can use the same generic writable directory projection and exact
Secret name; this local profile supplies no Google app or domain values. These files prepare a
package only: no image, replica, source activation or live deployment is changed by their addition.

`kubectl kustomize deploy/local/collaboration-app-bootstrap` is an offline preview combining the
unchanged base workload specification with these empty slots. Do not apply that bootstrap render
over an existing deployment. Use the base profile for subsequent workload updates.

Kubernetes documents the [eventually consistent directory projection and the subPath restriction](https://kubernetes.io/docs/concepts/configuration/secret/#using-secrets-as-files-from-a-pod).
