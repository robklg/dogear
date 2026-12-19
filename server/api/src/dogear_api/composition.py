"""Composition root of the core server: the one place that wires real parts together."""

from fastapi import FastAPI

from dogear_api import server
from dogear_api.services.system import System

# The path under which api/openapi.yaml places every operation.
API_PREFIX = "/api"


def create_app() -> FastAPI:
    return server.create_app(system=System(), prefix=API_PREFIX)
