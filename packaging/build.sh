#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p dist
export GOTOOLCHAIN=go1.27.5
export CGO_ENABLED=0 GOARCH=amd64
GOOS=linux go build -trimpath -ldflags="-s -w" -o dist/Lyd launcher.go
GOOS=windows go build -trimpath -ldflags="-s -w" -o dist/Lyd-Windows-x64.exe launcher.go
tar --owner=0 --group=0 --numeric-owner -C dist -czf dist/Lyd-Linux-x64.tar.gz Lyd
(cd dist && sha256sum Lyd-Windows-x64.exe Lyd-Linux-x64.tar.gz > SHA256SUMS.txt)
