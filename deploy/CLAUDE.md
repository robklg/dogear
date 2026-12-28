# Deploy

The shape of the app on Kubernetes, the same for every instance, rendered
with kustomize. An instance supplies the namespace, the image registry and
tags, its limits and network policies towards its proxy, the ConfigMap
`dogear-settings` (`DOGEAR_BOOK_CATALOGUE`, `DOGEAR_FALLBACK_CATALOGUE`,
`DOGEAR_LLM_PROVIDER`, `DOGEAR_RECOGNISER`, `DOGEAR_PAGE_READER`, and
optionally `DOGEAR_ASSESSMENT_MODEL`, `DOGEAR_PHOTO_MODEL`, `DOGEAR_TEXT_MODEL`, `DOGEAR_PAGE_MODEL`,
`DOGEAR_PAGE_BREAK_MODEL`, `DOGEAR_STORY_NOTE_MODEL`,
`DOGEAR_RETELLING_MODEL`, `DOGEAR_HARD_WORD_MODEL`, `DOGEAR_UNDERLINE_MODEL`,
`DOGEAR_KEEP_PHOTOS`, `DOGEAR_DICTIONARY` and `DOGEAR_DICTIONARY_CONTACT`),
the Secret `database-app` (`host`, `port`, `dbname`, `username`, `password`)
and, where the LLM provider, the recogniser or the page reader is `anthropic`, the Secret
`anthropic` (`api-key`) and, where the fallback catalogue is `google_books`,
the Secret `google-books` (`api-key`).
`make deploy-lint` checks the rendered manifests.

`DOGEAR_KEEP_PHOTOS`, quoted (`"on"` or `"1"` to `"30"` days), keeps photos of
pages and raw answers. A maintainer reads them with
`kubectl exec deploy/core-server -- python -m dogear_api.cli export-kept --reader bookworm --page 12 | tar -x`.
A backup holds them until it is deleted; a logical backup can leave out the data
of the tables `kept_photos` and `raw_answers`.

With `DOGEAR_DICTIONARY` `wiktionary`, the core server needs egress to
`nl.wiktionary.org` and `en.wiktionary.org`.

## Requirements

### DEPLOY-001 Nothing of an instance
The manifests of `deploy/` shall hold no Secret, no credential, no host
name, no memory figure and no namespace.
Rationale: the repository is public and serves every instance; an instance
supplies these itself.

### DEPLOY-002 Migrations before the core server
When a pod of the core server starts, the pod shall apply the migrations
before the core server serves a request.
Rationale: a core server of a new version never meets the schema of an old
one.

### DEPLOY-003 The worker answers the core server only
The manifests of `deploy/` shall admit connections to the worker from the
core server only.
Rationale: the worker checks no sign-in.

### DEPLOY-004 Only a checked commit is deployed
The CI of the repository shall publish and deploy a commit of the main
branch only after every check of that commit passed.
Rationale: an instance runs only checked code.

### DEPLOY-005 No deployment goes back
If the deployed commit is newer than a commit of the main branch, then the
release shall leave the deploy repository unchanged.
Rationale: two pushes in quick succession end on the newer one; going back
is a decision taken in the deploy repository.

### DEPLOY-006 A refused push is tried again
If the registry refuses the push of an image, then the CI of the repository
shall push it again, up to 5 attempts in all, and then fail.
Rationale: a registry fault of a moment does not stop a deployment.

## Decisions

- Each image is named as `make build` tags it (`dogear-<target>`). Reason:
  the manifests name no registry or account.
- Migrations run in an init container of the core server. Reason: it works
  on the first deployment and with any deployment tool.
- `make release` writes into a deploy repository: `base/` receives the
  manifests of `deploy/` and the image of each target tagged with the
  commit, and `base/VERSION` holds the commit. Reason: one commit there
  moves manifests and images together, and CI writes only into `base/`.
