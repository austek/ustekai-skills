# GitOps review checklist

For reviewing changed manifests and charts. Rules: [SKILL.md](SKILL.md).

| When a change | Verify | Severity |
|---|---|---|
| Adds a secret, token or password | No value is in Git, base64 included | Critical |
| Renames or removes a resource under `prune: true` | Deleting the live object, and its data, is intended | Critical |
| Changes a `selector` of an existing Deployment or StatefulSet | The field is immutable, so the sync fails | Critical |
| Adds or changes an `Application` | It names a restricted `AppProject` | Important |
| Sets a production image | A digest pins it | Important |
| Adds RBAC | It grants no wildcard verb or resource | Important |
| Adds a workload | It has requests, a readiness probe and a non-root security context | Important |
| Edits a Kustomize base | Every overlay that uses it still renders | Important |
| Edits a Helm template | It renders with default values and with each environment's values | Important |
