# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the pinned command-line tools that no package manager of the project provides.

Goal: every working copy and CI run the same version of each tool. A tool is
downloaded from its release page into ``.tools/bin``, which git ignores, and
is accepted only when its SHA-256 checksum equals the one recorded here. A
download is the program itself, or an archive that holds it.

The module uses the standard library only.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import os
import platform
import sys
import tarfile
import tempfile
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

DIRECTORY = Path(".tools") / "bin"
REDIRECTS = (301, 302, 303, 307, 308)
ARCHIVE_SUFFIX = ".tar.gz"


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
# Reports a migration that loses data or holds a long lock, from its SQL.
SQUAWK = Tool(
    name="squawk",
    version="2.75.0",
    releases="github.com/sbdchd/squawk/releases/download/v2.75.0",
    assets={
        ("Darwin", "arm64"): Asset(
            "squawk-darwin-arm64",
            "7bf59e81ba20e523cf31bfad4cb2664fec300456bf9014b35cba6d49e5d5c5aa",
        ),
        ("Darwin", "x86_64"): Asset(
            "squawk-darwin-x64",
            "d688d4940b29f08a138ffe5a133e781593d790c2b5f8f301865ddbcc4c90fc2f",
        ),
        ("Linux", "x86_64"): Asset(
            "squawk-linux-x64",
            "def514307e277cb4cd3a9de2c5c7b8eb1b600d02466afe45266b55737a2d6cc0",
        ),
        ("Linux", "aarch64"): Asset(
            "squawk-linux-arm64",
            "75deab7c0b2982f6806fdde1ba03d7505d06d5c906e34793d985177351d48b77",
        ),
    },
)
# Reports a mistake in a workflow under .github/workflows before GitHub runs it.
ACTIONLINT = Tool(
    name="actionlint",
    version="1.7.12",
    releases="github.com/rhysd/actionlint/releases/download/v1.7.12",
    assets={
        ("Darwin", "arm64"): Asset(
            "actionlint_1.7.12_darwin_arm64.tar.gz",
            "aba9ced2dee8d27fecca3dc7feb1a7f9a52caefa1eb46f3271ea66b6e0e6953f",
        ),
        ("Darwin", "x86_64"): Asset(
            "actionlint_1.7.12_darwin_amd64.tar.gz",
            "5b44c3bc2255115c9b69e30efc0fecdf498fdb63c5d58e17084fd5f16324c644",
        ),
        ("Linux", "x86_64"): Asset(
            "actionlint_1.7.12_linux_amd64.tar.gz",
            "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8",
        ),
        ("Linux", "aarch64"): Asset(
            "actionlint_1.7.12_linux_arm64.tar.gz",
            "325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6",
        ),
    },
)
# Renders the manifests of deploy/ as a deployment tool reads them.
KUSTOMIZE = Tool(
    name="kustomize",
    version="5.8.3",
    releases="github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2Fv5.8.3",
    assets={
        ("Darwin", "arm64"): Asset(
            "kustomize_v5.8.3_darwin_arm64.tar.gz",
            "4cbb08e209d8fff47cd60bfb6407daaf5ee699f9b9295849a1065024fac2d1ef",
        ),
        ("Darwin", "x86_64"): Asset(
            "kustomize_v5.8.3_darwin_amd64.tar.gz",
            "d08fb85846c3d977f0e2a66e7ff45f1b5264c294685e5e726e1a8bdfe0da8dee",
        ),
        ("Linux", "x86_64"): Asset(
            "kustomize_v5.8.3_linux_amd64.tar.gz",
            "cb9e31198d3f63b44848bd0afc4c8efc56e6cfef9c93a4a39a211940e6decd61",
        ),
        ("Linux", "aarch64"): Asset(
            "kustomize_v5.8.3_linux_arm64.tar.gz",
            "9867b76482cfc6d25b546abc1d2b5a32bd137505aba640649b4b378f64f6d68f",
        ),
    },
)
# Reports a rendered manifest that the Kubernetes API would refuse.
KUBECONFORM = Tool(
    name="kubeconform",
    version="0.8.0",
    releases="github.com/yannh/kubeconform/releases/download/v0.8.0",
    assets={
        ("Darwin", "arm64"): Asset(
            "kubeconform-darwin-arm64.tar.gz",
            "f84f4dfbebf4a6b0b230385fa065a39ea35e02608c2b50d025dcf64775a69d67",
        ),
        ("Darwin", "x86_64"): Asset(
            "kubeconform-darwin-amd64.tar.gz",
            "71dbc87ac9f24099a62b93570e65aa06312ba6ac8aea63b7f86e9d999edf5a92",
        ),
        ("Linux", "x86_64"): Asset(
            "kubeconform-linux-amd64.tar.gz",
            "9bc2bffbf71f261128533edaf912153948b7ff238f9a531ae6d34466ec287883",
        ),
        ("Linux", "aarch64"): Asset(
            "kubeconform-linux-arm64.tar.gz",
            "1f53fc8e81258197a35e8603054162a5af1de8c5af13746c71ab680d9534ed87",
        ),
    },
)
TOOLS = (OASDIFF, SQUAWK, ACTIONLINT, KUSTOMIZE, KUBECONFORM)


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
    """Return the version of the program that is installed, or nothing when it is missing."""
    marker = directory / f"{tool.name}.version"
    if not marker.is_file() or not (directory / tool.name).is_file():
        return ""
    return marker.read_text(encoding="utf-8").strip()


def program_of(tool: Tool, asset: Asset, content: bytes) -> bytes:
    """Return the program of a download: the file of that name in an archive, or all of it."""
    if not asset.name.endswith(ARCHIVE_SUFFIX):
        return content
    with tarfile.open(fileobj=io.BytesIO(content)) as files:
        try:
            member = files.extractfile(tool.name)
        except KeyError:
            member = None
        if member is None:
            raise LookupError(f"{asset.name} holds no file named {tool.name}")
        return member.read()


def place(program: bytes, target: Path) -> None:
    """Write a program beside its place and move it there, so a running copy stays whole."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            _ = file.write(program)
        temporary.chmod(0o755)
        _ = temporary.replace(target)
    except OSError:
        temporary.unlink()
        raise


def install(tool: Tool, directory: Path) -> None:
    asset = asset_for(tool, platform.system(), platform.machine())
    content = verified(download(f"https://{tool.releases}/{asset.name}"), asset.sha256)
    place(program_of(tool, asset, content), directory / tool.name)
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
