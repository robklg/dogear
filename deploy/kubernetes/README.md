# Dogear on Kubernetes

`deploy/` holds the manifests of the app as a [kustomize](https://kustomize.io) base:
three Deployments, their Services and the network policy of the worker. It names no
namespace, host or limit. You add those in a small repository of your own. Read
[Before you start](../README.md#before-you-start) first.

You need:

- a cluster with x86-64 nodes, an ingress controller, and a network plugin that
  enforces NetworkPolicy. The assessment worker checks no sign-in, so that policy is
  what protects it.
- a certificate for the name of the app. The example uses
  [cert-manager](https://cert-manager.io).
- PostgreSQL. The example uses the [CloudNativePG](https://cloudnative-pg.io) operator.

## Write your instance

Make a **private** repository with these four files. Replace `<owner>` by the account
that holds the app on GitHub, in lower case, and `<commit>` by the full hash of a
commit on `main` with a green check mark: CI publishes images only for a commit that
passed every check.

`kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: dogear
resources:
  - https://github.com/<owner>/dogear//deploy?ref=<commit>
  - database.yaml
  - ingress.yaml
  - network-policy.yaml
images:
  - name: dogear-core-server
    newName: ghcr.io/<owner>/dogear-core-server
    newTag: &commit <commit>
  - name: dogear-worker
    newName: ghcr.io/<owner>/dogear-worker
    newTag: *commit
  - name: dogear-browser-app
    newName: ghcr.io/<owner>/dogear-browser-app
    newTag: *commit
configMapGenerator:
  - name: dogear-settings
    literals:
      - DOGEAR_BOOK_CATALOGUE=open_library
      - DOGEAR_FALLBACK_CATALOGUE=none
      - DOGEAR_LLM_PROVIDER=anthropic
      - DOGEAR_RECOGNISER=anthropic
      - DOGEAR_PAGE_READER=anthropic
```

kustomize gives the ConfigMap a name with a hash of its content, so a changed setting
restarts the pods by itself. [Settings](../README.md#settings) describes them all.

`database.yaml`:

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: database
spec:
  instances: 1
  imageName: ghcr.io/cloudnative-pg/postgresql:18
  storage:
    size: 2Gi
  bootstrap:
    initdb:
      database: dogear
      owner: dogear
```

CloudNativePG writes the Secret `database-app`, which the core server reads. With
another PostgreSQL, leave this file out and create that Secret yourself, with the keys
`host`, `port`, `dbname`, `username` and `password`. The password becomes part of a
URL, so use letters and digits only.

`ingress.yaml`, with your own name, ingress class and issuer:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: dogear
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt
spec:
  ingressClassName: traefik
  tls:
    - hosts: [dogear.example.com]
      secretName: dogear-tls
  rules:
    - host: dogear.example.com
      http:
        paths:
          - path: /api
            pathType: Prefix
            backend: {service: {name: core-server, port: {name: http}}}
          - path: /
            pathType: Prefix
            backend: {service: {name: browser-app, port: {name: http}}}
```

The proxy has to accept requests of 3 MB, the size of a photo, and wait two minutes
for an answer. With ingress-nginx, that takes the annotations
`nginx.ingress.kubernetes.io/proxy-body-size: 3m` and
`nginx.ingress.kubernetes.io/proxy-read-timeout: "120"`.

`network-policy.yaml` closes the namespace and opens what the app needs. Put in the
namespaces of your ingress controller and of the CloudNativePG operator:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-ingress
spec:
  podSelector: {}
  policyTypes: [Ingress]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: from-ingress-controller
spec:
  podSelector:
    matchExpressions:
      - {key: app.kubernetes.io/name, operator: In, values: [core-server, browser-app]}
  policyTypes: [Ingress]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: traefik}
      ports:
        - {port: 8000, protocol: TCP}
        - {port: 8080, protocol: TCP}
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: database
spec:
  podSelector:
    matchLabels: {cnpg.io/cluster: database}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {app.kubernetes.io/name: core-server}
      ports:
        - {port: 5432, protocol: TCP}
    - from:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: cnpg-system}
      ports:
        - {port: 8000, protocol: TCP}
```

The base sets no memory limits. When idle, the core server and the worker use about
100 MB each; 256 MB is a reasonable limit to start with. Add it with a LimitRange or
a patch.

## Install

The Secret with the key of the Claude API stays out of git.

```sh
kubectl create namespace dogear
kubectl label namespace dogear pod-security.kubernetes.io/enforce=restricted
read -rs KEY    # paste the key and press Enter
printf %s "$KEY" | kubectl create secret generic anthropic --namespace dogear \
  --from-file=api-key=/dev/stdin
kubectl apply --kustomize .
kubectl get pods --namespace dogear --watch
```

The core server waits for the database and applies the migrations before it starts.
Google Books, if you use it, needs a Secret `google-books` with the key `api-key`.

Then create an account for yourself and one for each reader. The command asks for the
password.

```sh
kubectl exec -it --namespace dogear deploy/core-server -- \
  python -m dogear_api.cli create-account <name> parent
kubectl exec -it --namespace dogear deploy/core-server -- \
  python -m dogear_api.cli create-account <name> reader
```

## Update

Make a backup, put the hash of a newer commit in both places of `kustomization.yaml`,
and apply it. An older version does not undo the migrations of a newer one, so going
back can need that backup.

## Deploy from git with Argo CD

[Argo CD](https://argo-cd.readthedocs.io) can follow your repository, so that a commit
there is a deployment and `git revert` takes it back. Give Argo CD a read-only deploy
key of the repository, and apply this once by hand:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: dogear
  namespace: argocd
spec:
  project: default
  source:
    repoURL: git@github.com:<owner>/<deploy repository>.git
    targetRevision: main
    path: .
  destination:
    server: https://kubernetes.default.svc
    namespace: dogear
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

Protect the database from a mistake in git, with this annotation on the Cluster in
`database.yaml`:

```yaml
metadata:
  name: database
  annotations:
    argocd.argoproj.io/sync-options: Prune=false,Delete=false
```

## Deploy every commit by itself

If you develop the app in a fork, its CI can write each commit of `main` that passed
every check into your repository, and Argo CD then deploys it.

1. Enable the workflows of the fork. Its first run on `main` publishes the images under
    your account. If the three packages are private, make them public or give the cluster a
    pull secret.
2. Create a deploy key with write access on your deploy repository.
3. In the fork, create the environment `production`, limited to the branch `main`, with
    the secret `DEPLOY_KEY` (the private key) and the variable `DEPLOY_REPOSITORY`
    (`<owner>/<deploy repository>`).
4. In the `kustomization.yaml` of your deploy repository, replace the URL under
    `resources` by `base` and remove `images`. CI writes the directory `base/`, with the
    manifests and the image tags together. Change nothing in it by hand. Make this
    change once CI has written `base/`.

## Back up

Everything the app stores is in PostgreSQL. CloudNativePG can
[back up to object storage](https://cloudnative-pg.io/documentation/current/backup/).
For one dump by hand, without the photos and model answers that `DOGEAR_KEEP_PHOTOS`
keeps for a short time:

```sh
kubectl exec --namespace dogear database-1 --container postgres -- \
  pg_dump --no-owner --no-privileges \
  --exclude-table-data=kept_photos --exclude-table-data=raw_answers dogear \
  | gzip > dogear-$(date +%F).sql.gz
```

Backups hold what your children read and wrote, so store them with care, and try a
restore once before you need it.

## When something is wrong

| You see | Look at |
| --- | --- |
| `core-server` stays in `Init` | `kubectl logs deploy/core-server --container migrate`; the database is not ready, or a policy blocks it |
| `CreateContainerConfigError` | the ConfigMap `dogear-settings` or the Secret `database-app` is missing |
| `worker` or `core-server` in `CrashLoopBackOff` | its log names the setting that is wrong or empty |
| `ImagePullBackOff` | the commit has no images: its checks failed or still run |
| `exec format error` | the node is not x86-64; build the images yourself with `make publish` |
| 413 or 504 for a photo | the limits of the ingress controller above |
