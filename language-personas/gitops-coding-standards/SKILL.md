---
name: gitops-coding-standards
description: Use when writing, reviewing or refactoring Kubernetes manifests, Kustomize bases and overlays, Helm charts or Argo CD Applications, including any YAML file with `apiVersion` and `kind` keys.
paths:
  - "**/kustomization.yaml"
  - "**/Chart.yaml"
  - "**/templates/**/*.yaml"
  - "**/values*.yaml"
  - "**/overlays/**/*.yaml"
  - "**/argocd/**/*.yaml"
---

# GitOps Standards

The repository's own conventions beat these rules. Read a neighbouring application before adding one.

## Argo CD

- Name a dedicated `AppProject` that lists the allowed source repositories, destinations and resource kinds. Do not use
  `default`. When the repository has none, add one.
- `automated.prune: true` deletes live resources when they leave Git. Enable it only where the repository already does,
  and say so when you add it.
- Give an Application the `resources-finalizer.argocd.argoproj.io` finalizer only when deleting it must delete its
  workload.
- Order dependencies with `argocd.argoproj.io/sync-wave`, for example a namespace or CRD before its users.

## Images and versions

- Pin each production image by digest (`images[].digest` in Kustomize). A tag can move.
- When you do not know the digest, leave a placeholder that fails the build and say how to fill it. Do not invent one.
- Pin remote Kustomize bases and Helm chart versions to a tag or commit.

## Secrets

- Commit no secret value, base64 included. Reference an `ExternalSecret`, `SealedSecret` or SOPS file, whichever the
  repository uses.
- When the manifest only names a `Secret`, say who creates it.

## Kustomize and Helm

- Keep the base free of environment values. Put replicas, images and namespace in the overlay.
- Quote Helm values that YAML would read as another type, such as `"true"`, `"1.0"` or `"0755"`.
- Render a Helm list or map with `toYaml` and `nindent`.

## Validate before you report

Render first, then check the rendered output:

```bash
set -o pipefail   # without it, a failed render passes validation
kustomize build overlays/prod | kubeconform -strict -summary -ignore-missing-schemas
helm lint charts/app && helm template charts/app | kubeconform -strict -summary -ignore-missing-schemas
```

`-ignore-missing-schemas` skips custom resources such as `Application`. Name the skipped kinds in your report. When a
tool is not installed, say which check did not run.
