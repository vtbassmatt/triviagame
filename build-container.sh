#!/bin/sh
set -eu

if [ "$#" -gt 1 ]; then
    echo "Usage: sh build-container.sh [architecture]" >&2
    exit 1
fi

architecture=${1:-}
image=hub.vtbassmatt.com/triviagame
revision=$(git rev-parse HEAD)
short_revision=$(git rev-parse --short HEAD)
ref=$(git rev-parse --abbrev-ref HEAD)
clean=true
revision_tag="sha-$revision"
commit_hash=$short_revision
if [ -n "$(git status --porcelain)" ]; then
    clean=false
    revision_tag="$revision_tag-working"
    commit_hash="$short_revision-working"
fi

set -- --tag "$image:latest" \
    --tag "$image:$revision_tag" \
    --label "taphouse.git.long=$revision" \
    --label "taphouse.git.short=$short_revision" \
    --label "taphouse.git.clean=$clean" \
    --label "taphouse.git.ref=$ref" \
    --env "COMMIT_HASH=$commit_hash" \
    --env "DEPLOY_REF=$ref" \
    -f Containerfile
if [ -n "$architecture" ]; then
    set -- --arch "$architecture" "$@"
fi
podman build "$@" .
