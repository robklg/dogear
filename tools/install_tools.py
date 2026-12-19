# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the pinned command-line tools that no package manager of the project provides.

Goal: every working copy and CI run the same version of each tool. A tool is
downloaded from its release page into ``.tools/bin``, which git ignores, and
is accepted only when its SHA-256 checksum equals the one recorded here.

The module uses the standard library only.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import platform
import sys
import tarfile
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

DIRECTORY = Path(".tools") / "bin"
REDIRECTS = (301, 302, 303, 307, 308)


@dataclass(frozen=True)
class Asset:
    name: str
    sha256: str


@dataclass(frozen=True)
class Tool:
    name: str
    version: str
    releases: str
    assets: dict[tuple[str, str], Asset]


class ChecksumError(Exception):
    pass


# Reports breaking changes of api/openapi.yaml against the main branch.
OASDIFF = Tool(
    name="oasdiff",
    version="1.46.0",
    releases="github.com/oasdiff/oasdiff/releases/download/v1.46.0",
    assets={
        ("Darwin", "arm64"): Asset(
            "oasdiff_1.46.0_darwin_all.tar.gz",
            "a3e21a4d715f4b53ab2cef7cc5c8ec3da5916eefb60c318bf34a829ec0ab05ec",
        ),
        ("Darwin", "x86_64"): Asset(
            "oasdiff_1.46.0_darwin_all.tar.gz",
            "a3e21a4d715f4b53ab2cef7cc5c8ec3da5916eefb60c318bf34a829ec0ab05ec",
        ),
        ("Linux", "x86_64"): Asset(
            "oasdiff_1.46.0_linux_amd64.tar.gz",
            "f426537c8798109d096d2b72e63b02bfcc1de03f3b732c215032b872f76b39c9",
        ),
        ("Linux", "aarch64"): Asset(
            "oasdiff_1.46.0_linux_arm64.tar.gz",
            "10b4eaab5e1f43021a9963b9087710b0603c430cb14b24c5897568cffce275a9",
        ),
    },
)
TOOLS = (OASDIFF,)


def asset_for(tool: Tool, system: str, machine: str) -> Asset:
    try:
        return tool.assets[system, machine]
    except KeyError:
        raise LookupError(
            f"{tool.name} {tool.version} has no build for {system} {machine}"
        ) from None


def verified(content: bytes, sha256: str) -> bytes:
    found = hashlib.sha256(content).hexdigest()
    if found != sha256:
        raise ChecksumError(f"expected SHA-256 {sha256}, found {found}")
    return content


def download(url: str, redirects: int = 5) -> bytes:
    """Fetch a file over HTTPS only, following the redirects of a release page."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname is None:
        raise LookupError(f"{url} is not an HTTPS address")
    connection = http.client.HTTPSConnection(parts.hostname, timeout=60)
    try:
        connection.request("GET", f"{parts.path}?{parts.query}" if parts.query else parts.path)
        response = connection.getresponse()
        location = response.getheader("Location")
        if response.status in REDIRECTS and location is not None and redirects > 0:
            return download(urllib.parse.urljoin(url, location), redirects - 1)
        if response.status != http.client.OK:
            raise LookupError(f"{url} answered with status {response.status}")
        return response.read()
    finally:
        connection.close()


def installed_version(tool: Tool, directory: Path) -> str:
    marker = directory / f"{tool.name}.version"
    return marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""


def install(tool: Tool, directory: Path) -> None:
    asset = asset_for(tool, platform.system(), platform.machine())
    archive = verified(download(f"https://{tool.releases}/{asset.name}"), asset.sha256)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        member = files.extractfile(tool.name)
        if member is None:
            raise LookupError(f"{asset.name} holds no file named {tool.name}")
        binary = member.read()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / tool.name
    _ = target.write_bytes(binary)
    target.chmod(0o755)
    _ = (directory / f"{tool.name}.version").write_text(tool.version + "\n", encoding="utf-8")


def main() -> int:
    for tool in TOOLS:
        if installed_version(tool, DIRECTORY) == tool.version:
            continue
        try:
            install(tool, DIRECTORY)
        except (OSError, LookupError, ChecksumError) as error:
            print(f"cannot install {tool.name} {tool.version}: {error}", file=sys.stderr)
            return 1
        print(f"installed {tool.name} {tool.version} in {DIRECTORY}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
