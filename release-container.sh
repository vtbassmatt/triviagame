#!/bin/sh
set -eu

if [ -n "$(git status --porcelain)" ]; then
    echo "Git is dirty; commit changes before releasing." >&2
    exit 1
fi

image=hub.vtbassmatt.com/triviagame
revision=$(git rev-parse HEAD)

sh ./build-container.sh amd64
podman push "$image:sha-$revision"
podman push "$image:latest"
