"""Run Harbor's real Job/Trial/verifier path with positive and negative controls."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

_ENVIRONMENT = "evals.coding_agent.spike.environment:MicrosandboxEnvironment"
_PROBE_AGENT = "evals.coding_agent.spike.agent:WorkspaceProbeAgent"


def _run(output: Path, name: str, agent: str, expected_reward: int) -> None:
    task = Path(__file__).resolve().parent / "task"
    root = Path(__file__).resolve().parents[3]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root)
    subprocess.run(
        [
            "harbor",
            "run",
            "--path",
            str(task),
            "--agent",
            agent,
            "--env",
            _ENVIRONMENT,
            "--job-name",
            name,
            "--jobs-dir",
            str(output),
            "--n-concurrent",
            "1",
            "--n-samples",
            "1",
            "--max-retries",
            "0",
            "--no-force-build",
            "--no-stream",
            "--delete",
        ],
        cwd=root,
        env=env,
        check=True,
    )
    results = list((output / name).glob("*/result.json"))
    if len(results) != 1:
        raise RuntimeError(f"Expected one trial result for {name}, found {len(results)}.")
    result = json.loads(results[0].read_text(encoding="utf-8"))
    if result.get("exception_info") is not None:
        raise RuntimeError(f"{name} trial failed: {result['exception_info']}")
    verifier = result.get("verifier_result") or {}
    reward = (verifier.get("rewards") or {}).get("reward")
    if reward != expected_reward:
        raise RuntimeError(f"{name}: expected reward {expected_reward}, got {reward}.")
    print(f"{name}: reward={reward}; {results[0]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/harbor-spike") / uuid4().hex,
    )
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    _run(output, "positive", _PROBE_AGENT, expected_reward=1)
    _run(output, "negative", "nop", expected_reward=0)


if __name__ == "__main__":
    main()
