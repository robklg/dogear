# Dogear

A web application for kids who want to improve their reading: timed reading
sessions, a short quiz, a summary as practice, and progress over time.

## Setup

Requires git, GNU Make, Python 3.9 or later, uv and Node 22.19 or later. On
macOS, `brew bundle` installs them. `make run` also needs a container runtime
that provides `docker compose`.

1. Create `~/.config/dogear/private-terms.txt`. List one term per line that
   must stay out of the repository, such as names and places. An empty file
   is valid. The git hooks read it.
2. Run `make setup`.

`make` lists all targets. `make run-web` starts the browser app on a mock
API. `make run` starts the whole app. `make check` runs every check that
CI requires, apart from the build of the container images; its contract
tests and flow tests need the container runtime. `make build` builds the
container images of the core server, the assessment worker and the browser
app.

To try the app on a phone on the same network, install mkcert and run
`mkcert -install`. Install the root certificate in `mkcert -CAROOT` on the
phone and trust it. Then run `make lan-cert` and `make run-lan`.

To see what the app does and run your own instance, read
[deploy/README.md](deploy/README.md).

There is no public sign-up. `make account NAME=bookworm ROLE=reader` creates
an account and asks for its password.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
