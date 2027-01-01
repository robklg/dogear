# Dogear on one server

This runs the whole app with Docker Compose: the app, its database, and
[Caddy](https://caddyserver.com) as the proxy, which takes care of HTTPS. Read
[Before you start](../README.md#before-you-start) first.

You need:

- a computer that stays on, with [Docker Engine](https://docs.docker.com/engine/install/)
  and Docker Compose version 2 or later, git, and ports 80 and 443 free. The app itself
  uses about 300 MB of memory when idle; building it takes more, so 2 GB is a
  sensible minimum.
- a name for the app, one of these:
    - **a public name**, such as `dogear.example.com`, that points to the server, with
      ports 80 and 443 open to the internet. The certificate then needs no work.
    - **a name on your home network**, such as `dogear.home.arpa`, that your router or
      local DNS server points to the server. Nothing is open to the internet. Each
      device has to trust the certificate once.

## Install

1. Get the code. `<owner>` is the account that holds the app on GitHub.

    ```sh
    git clone https://github.com/<owner>/dogear.git
    cd dogear/deploy/server
    ```

2. Make your settings, and keep them to yourself: the file holds your secrets.

    ```sh
    cp example.env .env
    chmod 600 .env
    openssl rand -hex 24    # a password for the database
    ```

    Open `.env` and fill in the name, that password and the key of the Claude API.
    Every other setting is optional; add a line for
    [each one](../README.md#settings) that you want to change.

3. Build and start the app. The first time takes a few minutes.

    ```sh
    docker compose up --detach --build
    ```

4. Create an account for yourself and one for each reader. The command asks for the
    password.

    ```sh
    docker compose exec core-server python -m dogear_api.cli create-account <name> parent
    docker compose exec core-server python -m dogear_api.cli create-account <name> reader
    ```

5. Open `https://` and your name in a browser, and sign in. On a phone, add the page
    to the home screen to use it like an app.

## Trust the certificate on a home network

Skip this with a public name. For a name that ends in `.home.arpa`, `.internal` or
`.local`, Caddy signs the certificate itself. Copy its root certificate out:

```sh
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt dogear-root.crt
```

Bring the file to each device and install it as a trusted root certificate. On an
iPhone or iPad, install the profile and then switch it on under Settings › General ›
About › Certificate Trust Settings.

Never share the volume `proxy-data`: it holds the key of that root certificate, and
your devices trust whatever that key signs.

## Update

Make a backup first, since an update can change the database and there is no way
back without one. Then:

```sh
git pull
docker compose up --detach --build
```

Every commit on `main` is tested. A green check mark beside the newest commit on
GitHub tells that its tests have passed.

## Back up and restore

This writes everything that the app stores into one file. It leaves out the photos
and model answers that `DOGEAR_KEEP_PHOTOS` keeps for a short time.

```sh
docker compose exec -T postgres pg_dump --username dogear \
  --exclude-table-data=kept_photos --exclude-table-data=raw_answers dogear \
  | gzip > dogear-$(date +%F).sql.gz
```

Run it every day with cron, and copy the files to another computer. They hold what
your children read and wrote, so store them with care. Keep a copy of `.env` too.

To go back to a backup, which **replaces everything in the app**:

```sh
docker compose stop core-server
{ echo 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
  gunzip --stdout dogear-2030-01-31.sql.gz; } | docker compose exec -T postgres \
  psql --username dogear --quiet --set ON_ERROR_STOP=1 --single-transaction dogear
docker compose up --detach --build
```

If an update is the reason, run `git switch --detach <commit>` with the commit that you
had before, ahead of the last command. `git switch main` ends that later.

On a new server, do steps 1 to 3 of the installation first, and then this. Try it
once before you need it.

## When something is wrong

`docker compose ps --all` shows what runs. `migrate` is meant to have exited, with
code 0. `docker compose logs core-server`, or another service, shows why.

| You see | Look at |
| --- | --- |
| `set it in .env` | `.env` misses a value, or you are not in `deploy/server` |
| `worker` keeps restarting | its log names the setting; often `ANTHROPIC_API_KEY` is empty |
| A certificate warning on a public name | `docker compose logs proxy`; the name must point to the server, and ports 80 and 443 must be open |
| A certificate warning on a home network | the device does not trust the root certificate yet |
| `password authentication failed` | `POSTGRES_PASSWORD` was changed after the first start; put the old one back |
| The camera does not open | the address must start with `https://`, and the browser needs permission |

`docker compose down` stops the app and keeps its data. With `--volumes` it deletes
the data too.

## Use your own proxy

If the server already has a proxy, leave `proxy` out: remove it from a copy of
`compose.yaml` and publish the ports of `browser-app` (8080) and `core-server` (8000)
on `127.0.0.1`. Your proxy then has to:

- send `/api` to the core server, with the path unchanged, and everything else to the
  browser app;
- serve HTTPS;
- accept requests of 3 MB, the size of a photo, and wait two minutes for an answer.
  nginx needs `client_max_body_size 3m` and `proxy_read_timeout 120s`.
