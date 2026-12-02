#!/bin/bash
# Fresh-machine check: set up Tessera from nothing inside a bare python:3.12-slim
# container and run doctor, the unit tests, Harbor nop/oracle on samples/ and an
# offline replay of the pipeline from the bundled LLM cache.
#
# Run from the repository root on a Linux host with Docker:
#   docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \
#     -v "$PWD:$PWD" -v /tmp:/tmp -w "$PWD" python:3.12-slim bash scripts/clean_container_check.sh
# With -it the Tessera menu opens after the checks pass; from a script or CI, leave out -it.
#
# The repository and /tmp are mounted at the same paths as on the host because
# Tessera and Harbor start sibling containers through the host Docker daemon,
# which resolves bind-mount paths on the host. Re-clones ./target_repo.
set -euo pipefail

# Docker runs this script as root, so every file it creates in the mounted repository
# would belong to root on the host and need sudo to delete. When the script ends, also
# on Ctrl+C, hand everything back to whoever owns the repository folder.
HOST_OWNER=$(stat -c '%u:%g' .)
give_files_back() { chown -Rh "$HOST_OWNER" . 2>/dev/null || true; }
trap give_files_back EXIT
trap 'exit 130' INT TERM

T0=$(date +%s)
step() { echo; echo "=== [$(( $(date +%s) - T0 ))s] $*"; }

step "system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq --no-install-recommends git curl ca-certificates patch >/dev/null

step "docker CLI + compose + buildx plugins"
curl -fsSL https://download.docker.com/linux/static/stable/x86_64/docker-29.3.1.tgz | tar xz --strip-components 1 -C /usr/local/bin docker/docker
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-compose https://github.com/docker/compose/releases/download/v5.1.0/docker-compose-linux-x86_64
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-buildx https://github.com/docker/buildx/releases/download/v0.32.1/buildx-v0.32.1.linux-amd64
chmod +x /usr/local/lib/docker/cli-plugins/*
docker version --format 'client {{.Client.Version}} / server {{.Server.Version}}'

step "uv + harbor"
pip install -q uv "harbor==0.25.0"
harbor --version

step "target_repo at pinned commit"
git config --global --add safe.directory '*'
rm -rf target_repo
# Commit and image come from config.yaml; the repository URL and Dockerfile from the first sample package.
yaml_value() { sed -n "s/^[[:space:]]*$1:[[:space:]]*\"\{0,1\}\([^\"]*\)\"\{0,1\}[[:space:]]*$/\1/p" config.yaml | head -1; }
BASE_REF=$(yaml_value base_ref)
IMAGE=$(yaml_value docker_image)
SAMPLE=$(ls -d samples/*/ | head -1)
REPO_URL=$(sed -n 's/^repository = "\(.*\)"$/\1/p' "${SAMPLE}task.toml")
echo "repo=$REPO_URL base_ref=$BASE_REF image=$IMAGE sample=$SAMPLE"
git clone -q "$REPO_URL" target_repo
git -C target_repo checkout -q "$BASE_REF"
git -C target_repo rev-parse HEAD

step "build pinned image"
docker build -q -t "$IMAGE" "${SAMPLE}environment"

step "uv sync"
uv sync --frozen --extra dev

step "tessera doctor"
uv run tessera doctor

step "pytest"
uv run pytest tests/ -q

step "tessera verify samples/ (Harbor nop + oracle in Docker)"
uv run tessera verify samples/

step "tessera run --replay (whole pipeline on task_001 from saved LLM answers, no API key)"
# Tessera never overwrites tasks from an earlier run, so clear this check's own output first.
rm -rf jobs/clean_container_replay
uv run tessera run -n 1 --replay -o jobs/clean_container_replay

step "done"

# With `docker run -it` a person is watching: open the menu to explore the results (q quits).
# Without a terminal (scripts, CI) the check ends here and never waits for input.
if [ -t 0 ] && [ -t 1 ]; then
    step "opening the Tessera menu (q to quit)"
    uv run tessera
fi
