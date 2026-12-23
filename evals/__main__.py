"""`python -m evals`: see `CLAUDE.md`."""

import argparse
import asyncio
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from evals.anthropic_model import AnthropicModel
from evals.cases import JUDGE_PAIRS, TEXTS, load_judge_pairs, load_texts
from evals.models import Model
from evals.report import render
from evals.run import evaluate
from evals.session import Session

KEY = "ANTHROPIC_API_KEY"
BOUND = 15.0
USAGE_FAULT = 2


class Arguments(argparse.Namespace):
    run: str = ""
    texts: str = ""
    budget: float = BOUND


@dataclass(frozen=True)
class Places:
    """Where a run reads its texts and writes its answers."""

    runs: Path = Path(".work/evals")
    texts: Path = TEXTS
    pairs: Path = JUDGE_PAIRS


def main(
    argv: Sequence[str],
    environ: Mapping[str, str],
    make_model: Callable[[str], Model] = AnthropicModel,
    places: Places | None = None,
) -> int:
    places = places or Places()
    parser = argparse.ArgumentParser(prog="python -m evals")
    _ = parser.add_argument("--run", default="", help="the name of a run to start or continue")
    _ = parser.add_argument("--texts", default="", help="the texts, with commas; all by default")
    _ = parser.add_argument("--budget", type=float, default=BOUND, help="the bound in dollars")
    arguments = parser.parse_args(argv, namespace=Arguments())
    key = environ.get(KEY)
    if not key:
        _ = sys.stderr.write(f"{KEY} is not set, so no run starts.\n")
        return USAGE_FAULT
    named = tuple(name for name in arguments.texts.split(",") if name)
    loaded = load_texts(places.texts, named)
    judged = load_judge_pairs(places.pairs)
    directory = places.runs / (arguments.run or time.strftime("%Y%m%d-%H%M%S"))
    session = Session(make_model(key), directory, arguments.budget)
    _ = sys.stdout.write(f"Run {directory.name}: answers in {directory}\n")
    _ = sys.stdout.flush()
    report = render(asyncio.run(evaluate(session, loaded, judged)))
    _ = (directory / "report.md").write_text(report, encoding="utf-8")
    _ = sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
