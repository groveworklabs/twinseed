"""Docker runs a container with no network and removes it afterwards."""

import subprocess
import uuid

# busybox 1.37.0, pinned by its multi-architecture index digest.
IMAGE = (
    "busybox@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028"
)


def test_a_container_runs_with_no_network_and_is_removed() -> None:
    name = f"twinseed-smoke-{uuid.uuid4().hex}"
    try:
        run = subprocess.run(
            ["docker", "run", "--rm", "--name", name, "--network", "none",
             "--cpus", "1", "--memory", "128m", IMAGE,
             "sh", "-c", "ip -o link show up | cut -d: -f2; ip route; ip -6 route"],
            capture_output=True, text=True, timeout=180, check=True,
        )  # fmt: skip
        left = subprocess.run(
            ["docker", "ps", "--all", "--quiet", "--filter", f"name=^{name}$"],
            capture_output=True, text=True, timeout=30, check=True,
        )  # fmt: skip
    finally:
        # --rm removes it on success; this removes it if the run timed out.
        subprocess.run(
            ["docker", "rm", "--force", name], capture_output=True, timeout=60
        )
    # Only loopback is up and there is no route: the container has no network.
    # (Some kernels add idle tunnel devices to every namespace, so listing
    # /sys/class/net is not enough.)
    assert run.stdout.split() == ["lo"]
    assert left.stdout == ""
