# Dogear

The `dogear_api.server` package serves the Dogear API with FastAPI.
datamodel-code-generator generated it from the OpenAPI document, together with the `dogear_api.models` models of the `pydantic_v2.BaseModel` backend.
Generation overwrites every file of the package, as it does the models: keep your code outside the package, in the `dogear_api.services` modules of [Next steps](#next-steps), and regenerate the package instead of editing it; see [Regenerating](#regenerating).

FastAPI server generation is experimental.
The server supports the `pydantic_v2.BaseModel` and `pydantic_v2.dataclass` model backends, while client generation supports all five.

## Next steps

`main.py` serves the application: it imports your implementation of each router group and your `authorize` function from the `dogear_api.services` package beside this package, and passes them to `create_app`.
Generation writes each of these modules that is missing, with a stub for each method that raises `NotImplementedError`, and never overwrites or deletes one.

| Module | File | Defines |
| --- | --- | --- |
| `dogear_api.services.system` | `../services/system.py` | `class System(SystemService)` |
| `dogear_api.services.accounts` | `../services/accounts.py` | `class Accounts(AccountsService[object])` |
| `dogear_api.services.books` | `../services/books.py` | `class Books(BooksService[object])` |
| `dogear_api.services.reading` | `../services/reading.py` | `class Reading(ReadingService[object])` |
| `dogear_api.services.authorize` | `../services/authorize.py` | `def authorize(requirement_sets, credentials)` |

The file paths are relative to this README.
Replace each stub with your code, then run the application with an ASGI server, from the directory that holds the top-level package (add `--app-dir src` for a `src` layout):

```console
uv add uvicorn
uv run uvicorn dogear_api.server.main:app --reload
```

`fastapi dev` runs it too: `uv add "fastapi[standard]"`, then `uv run fastapi dev --entrypoint dogear_api.server.main:app` from the same directory, or `uv run --directory src fastapi dev --entrypoint dogear_api.server.main:app` for a `src` layout.
To pass other instances, such as fakes in tests, call `create_app` yourself; see [Implementing the services](#implementing-the-services).

### `dogear_api.services.system`

```python
"""Implement SystemService of dogear_api.server.services; dogear_api.server.main imports System from this module.

datamodel-code-generator wrote this module once, with a stub for each method, and never overwrites it. Generating the
server again updates the Protocol, so type checkers point at the methods to change.
"""

from __future__ import annotations

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import SystemService
from fastapi.responses import Response
from typing_extensions import override


class System(SystemService):
    """Implement the system operations."""

    @override
    async def get_health(
        self,
    ) -> models.Health | HTTPResult[models.Health | models.Fault | models.Unavailable] | Response:
        """
        Handle GET /health.
        """
        raise NotImplementedError

    @override
    async def get_readiness(
        self,
    ) -> models.Health | HTTPResult[models.Health | models.Fault | models.Unavailable] | Response:
        """
        Handle GET /readiness.
        """
        raise NotImplementedError
```

### `dogear_api.services.accounts`

```python
"""Implement AccountsService of dogear_api.server.services; dogear_api.server.main imports Accounts from this module.

datamodel-code-generator wrote this module once, with a stub for each method, and never overwrites it. Generating the
server again updates the Protocol, so type checkers point at the methods to change.
"""

from __future__ import annotations

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import AccountsService
from fastapi.responses import Response
from typing_extensions import override


class Accounts(AccountsService[object]):
    """Implement the accounts operations."""

    @override
    async def sign_in(
        self,
        *,
        body: models.Credentials,
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        """
        Handle POST /sign-in.
        """
        raise NotImplementedError

    @override
    async def sign_out(
        self,
        *,
        dogear_sign_in: str | None,
    ) -> None | HTTPResult[models.Fault] | Response:
        """
        Handle POST /sign-out.
        """
        raise NotImplementedError

    @override
    async def get_account(
        self,
        *,
        principal: object,
    ) -> models.Account | HTTPResult[models.Account | models.Problem | models.Fault] | Response:
        """
        Handle GET /account.
        """
        raise NotImplementedError
```

### `dogear_api.services.books`

```python
"""Implement BooksService of dogear_api.server.services; dogear_api.server.main imports Books from this module.

datamodel-code-generator wrote this module once, with a stub for each method, and never overwrites it. Generating the
server again updates the Protocol, so type checkers point at the methods to change.
"""

from __future__ import annotations

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import BooksService
from fastapi.responses import Response
from typing_extensions import override


class Books(BooksService[object]):
    """Implement the books operations."""

    @override
    async def list_books(
        self,
        *,
        principal: object,
    ) -> models.BookList | HTTPResult[models.BookList | models.Problem | models.Fault] | Response:
        """
        Handle GET /books.
        """
        raise NotImplementedError

    @override
    async def add_book(
        self,
        *,
        principal: object,
        body: models.NewBook,
    ) -> models.Book | HTTPResult[models.Book | models.Problem | models.Fault] | Response:
        """
        Handle POST /books.
        """
        raise NotImplementedError
```

### `dogear_api.services.reading`

```python
"""Implement ReadingService of dogear_api.server.services; dogear_api.server.main imports Reading from this module.

datamodel-code-generator wrote this module once, with a stub for each method, and never overwrites it. Generating the
server again updates the Protocol, so type checkers point at the methods to change.
"""

from __future__ import annotations

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import ReadingService
from fastapi.responses import Response
from typing_extensions import override
from uuid import UUID


class Reading(ReadingService[object]):
    """Implement the reading operations."""

    @override
    async def start_reading_session(
        self,
        *,
        principal: object,
        readingSessionId: UUID,
        body: models.ReadingStart,
    ) -> (
        models.ReadingSession
        | HTTPResult[models.ReadingSession | models.Problem | models.Fault]
        | Response
    ):
        """
        Handle PUT /reading-sessions/{readingSessionId}.
        """
        raise NotImplementedError

    @override
    async def get_reading_session(
        self,
        *,
        principal: object,
        readingSessionId: UUID,
    ) -> (
        models.ReadingSession
        | HTTPResult[models.ReadingSession | models.Problem | models.Fault]
        | Response
    ):
        """
        Handle GET /reading-sessions/{readingSessionId}.
        """
        raise NotImplementedError

    @override
    async def stop_reading(
        self,
        *,
        principal: object,
        readingSessionId: UUID,
        body: models.ReadingStop,
    ) -> (
        models.ReadingSession
        | HTTPResult[models.ReadingSession | models.Problem | models.Fault]
        | Response
    ):
        """
        Handle PUT /reading-sessions/{readingSessionId}/stop.
        """
        raise NotImplementedError

    @override
    async def submit_summary(
        self,
        *,
        principal: object,
        readingSessionId: UUID,
        body: models.NewSummary,
    ) -> (
        models.ReadingSession
        | HTTPResult[models.ReadingSession | models.Problem | models.Fault]
        | Response
    ):
        """
        Handle PUT /reading-sessions/{readingSessionId}/summary.
        """
        raise NotImplementedError
```

### `dogear_api.services.authorize`

```python
"""Authorize the secured operations of dogear_api.server; dogear_api.server.main imports authorize from this module.

datamodel-code-generator wrote this module once, with a stub, and never overwrites it.
"""

from __future__ import annotations

from dogear_api.server import Credentials, RequirementSets


def authorize(requirement_sets: RequirementSets, credentials: Credentials) -> object:
    """Return the principal of the credentials, or raise HTTPException to refuse the request.

    A secured operation passes its requirement sets whose every scheme presented a credential, in declaration order,
    and the credentials by scheme name; its service method receives the principal as its principal argument.
    """
    raise NotImplementedError
```

## Dependencies

The package needs these distributions at run time:

- `fastapi>=0.141.1`
- `pydantic>=2.14.0`
- `typing-extensions>=4.16`

Add them to your project with the command each generation prints:

```console
uv add "fastapi>=0.141.1" "pydantic>=2.14.0" "typing-extensions>=4.16"
```

Running the application also needs an ASGI server: `uvicorn`, or `fastapi[standard]` for `fastapi dev`, as in [Next steps](#next-steps).

## Operations

| Service | Method | HTTP method | Path | Operation reference |
| --- | --- | --- | --- | --- |
| `SystemService` | `get_health` | GET | `/health` | `/paths/~1health/get` |
| `SystemService` | `get_readiness` | GET | `/readiness` | `/paths/~1readiness/get` |
| `AccountsService` | `sign_in` | POST | `/sign-in` | `/paths/~1sign-in/post` |
| `AccountsService` | `sign_out` | POST | `/sign-out` | `/paths/~1sign-out/post` |
| `AccountsService` | `get_account` | GET | `/account` | `/paths/~1account/get` |
| `BooksService` | `list_books` | GET | `/books` | `/paths/~1books/get` |
| `BooksService` | `add_book` | POST | `/books` | `/paths/~1books/post` |
| `ReadingService` | `start_reading_session` | PUT | `/reading-sessions/{readingSessionId}` | `/paths/~1reading-sessions~1{readingSessionId}/put` |
| `ReadingService` | `get_reading_session` | GET | `/reading-sessions/{readingSessionId}` | `/paths/~1reading-sessions~1{readingSessionId}/get` |
| `ReadingService` | `stop_reading` | PUT | `/reading-sessions/{readingSessionId}/stop` | `/paths/~1reading-sessions~1{readingSessionId}~1stop/put` |
| `ReadingService` | `submit_summary` | PUT | `/reading-sessions/{readingSessionId}/summary` | `/paths/~1reading-sessions~1{readingSessionId}~1summary/put` |

`operation_dependencies` takes the method names, the keys of `OperationDependencies`; the per-operation generation settings, such as `--server-handler-modes`, take the operation references.

## Implementing the services

`services.py` declares a Protocol for each router group, with an abstract method for each operation of the group.
A method takes the operation's arguments as keywords, with `None` for an optional parameter or body the request omits, and returns the value to send, an `HTTPResult` with another declared status, headers, or both, or a `Response` sent as it is.
`main.py` passes an instance of each group's class to `create_app` under the group's name.
Subclass the Protocol, so that type checkers report a missing or mismatched method and Python refuses to create an instance while a method is missing; any other object with the same methods is checked where you pass it.
The package looks each method up when it registers the routes, and refuses a coroutine function where the operation's handler mode needs a plain method, or the reverse, and a method that cannot take the keyword arguments of its operation; type checkers check their types.
The Protocols of groups with secured operations take the type of the principal your `authorize` callback returns.

Call `create_app` yourself to pass other instances.
Tests pass fakes, as this pytest test does with FastAPI's `TestClient`, which needs `httpx2`: each fake subclasses your class of its group and overrides the methods the test calls.
An application that builds its services with arguments, such as a database pool or settings, calls `create_app` in a module of its own and runs that module's application instead of `main.py`'s.

```python
from fastapi.testclient import TestClient

from dogear_api.server import Credentials, RequirementSets, create_app
from dogear_api.services.system import System
from dogear_api.services.accounts import Accounts
from dogear_api.services.books import Books
from dogear_api.services.reading import Reading


class FakeSystem(System):
    """Override the methods the test calls, such as `get_health`."""


class FakeAccounts(Accounts):
    """Override the methods the test calls, such as `sign_in`."""


class FakeBooks(Books):
    """Override the methods the test calls, such as `list_books`."""


class FakeReading(Reading):
    """Override the methods the test calls, such as `start_reading_session`."""


def authorize(requirement_sets: RequirementSets, credentials: Credentials) -> object:
    ...


def test_app() -> None:
    with TestClient(create_app(system=FakeSystem(), accounts=FakeAccounts(), books=FakeBooks(), reading=FakeReading(), authorize=authorize)) as client:
        ...
```

`create_app` passes its other keyword arguments, such as `lifespan`, `middleware`, or `dependencies`, to `FastAPI`, over the title, version, and other metadata of the source document.
To keep your own `FastAPI` application, include the router:

```python
from fastapi import FastAPI

from dogear_api.server import build_router
from dogear_api.services.system import System
from dogear_api.services.accounts import Accounts
from dogear_api.services.books import Books
from dogear_api.services.reading import Reading
from dogear_api.services.authorize import authorize

app = FastAPI()
app.include_router(build_router(system=System(), accounts=Accounts(), books=Books(), reading=Reading(), authorize=authorize))
```

## Authentication

The secured operations use these security schemes:

- `signIn`: an API key in the `dogear_sign_in` cookie

`security.py` declares one FastAPI dependency for each scheme; replace one with `app.dependency_overrides`, for example to read a scheme no FastAPI class reads.
Each secured operation calls `authorize` once with its requirement sets whose every scheme presented a credential, in declaration order, and the credentials by scheme name, and receives the principal it returns.
`authorize` checks the credentials, tokens, and scopes, and rejects a request by raising `HTTPException`, such as `403`; it may be a coroutine function.
A request that presents no complete requirement set answers `401`, unless the operation also accepts no credentials, in which case it receives `None`.
The package never contacts a token endpoint.

## Served OpenAPI document

`create_app` serves the part of the source document the selected operations use, which generation writes into `_generated/openapi.json`; the application reads it on the first request for it.
`_generated/openapi.json` is package data, so a distribution that holds the package must include it: Hatchling, uv_build, poetry-core, pdm-backend, and flit_core include it by default, while setuptools needs it in `package-data` or `MANIFEST.in`.
`create_app(..., source_openapi=False)` serves FastAPI's own document instead, built from the routes and the models they declare, in which an optional parameter or request body is `anyOf` of its type and `null`.
An application of your own that includes `build_router(...)` serves FastAPI's document unless it calls `serve_source_openapi(app)`, imported from `dogear_api.server`.

## Validation

The models are the contract: FastAPI validates parameters, bodies, and responses with the generated model types, so the model generation settings decide how strictly a value follows the OpenAPI document.
Parameter styles, parameter types, and media types that FastAPI cannot read, such as deepObject parameters or cookie arrays, strict integers, numbers, and booleans, text and binary bodies, and multipart forms, pass through generated adapters.
An adapter parses the HTTP syntax, then validates the value with the model's `TypeAdapter`; it answers `400` for malformed syntax, `415` for an undeclared media type, and `422`, with FastAPI's error records, for an invalid value.
A repeated single value is taken as FastAPI takes it, by adapters too: the last query value, cookie, form field, and object member, and the first header.
A cookie parameter with a single value arrives as the request sent it, without percent-decoding.
Adapters accept integers and numbers as JSON writes them and booleans as `true` or `false`, which is fewer spellings than FastAPI accepts for the parameters it reads.

## Production settings

A request that fails validation answers `422` with FastAPI's `{"detail": [...]}` records.
`create_app` keeps the `type`, `loc`, and `msg` of each record and leaves out the `input` and `ctx` FastAPI adds, and pydantic's `url`, so the response does not return the rejected value as such.
`loc` and `msg` are pydantic's and can still hold text the client chose: a mapping key or an unexpected field name, a discriminator tag, or the message of a validator of your own.
An application of your own that includes `build_router(...)` keeps FastAPI's records; register the same handler with `app.add_exception_handler(RequestValidationError, validation_error_handler)`, importing `validation_error_handler` from `dogear_api.server`.
To send other error bodies, pass FastAPI's `exception_handlers` to `create_app`; its entry for `RequestValidationError` replaces the package's.
A result that fails its response model answers `500` without details, and the error, with the values, goes to the server log, as in any FastAPI application.
`create_app(..., docs_url=None, redoc_url=None, openapi_url=None)` removes `/docs`, `/redoc`, and `/openapi.json`.
The `server` response header belongs to the ASGI server, not to the application: uvicorn leaves it out with `--no-server-header`.

## Regenerating

Run the same generation again whenever the OpenAPI document changes; the `--check` option reports the files it would change without writing them.
Generation overwrites every generated file, restoring any you edited or deleted, and never deletes one: delete the modules of removed operations yourself, which `--check` lists as extra files.
When an operation is added, removed, or changed, its method in `services.py` changes with it, so type checkers point at the implementations to update, and Python refuses to create an instance of a subclass that lacks a new method.
Generation writes only the missing modules of `dogear_api.services`: a new router group gets its module with stubs, and the module of a renamed or removed group stays for you to move or delete.
The `dogear_api.services` package belongs to this server alone, as the docstring of its `__init__.py` records: generation refuses another server package beside this one, in a later run or in the same batch, since that package would import its implementations from it too, whatever the docstring says.
Put each server package under a parent package of its own.
A server package renamed or moved within the parent package, or spelled from another import root, takes the package over while no other generated server package is beside it, and generation rewrites the docstring to name it, as `--check` reports and a notice says.
After a take-over, the modules of `dogear_api.services` still import the server package they were written for, as in `from <old package>.services import ...`: update those imports to `dogear_api.server` yourself, since generation never rewrites them.
Each generation prints the `uv add` command that adds the runtime dependencies of the package to your project;
run it again when a new version of datamodel-code-generator changes them.
