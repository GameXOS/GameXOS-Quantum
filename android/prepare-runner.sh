#!/usr/bin/env bash
set -euo pipefail
[[ $(uname -m) == x86_64 ]] || { echo 'x86_64 required'; exit 1; }
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required'; exit 1; }
(( EUID != 0 )) || { echo 'Run as a normal user'; exit 1; }
sudo apt-get update
sudo apt-get install -y git git-lfs repo gnupg flex bison build-essential zip curl zlib1g-dev libc6-dev-i386 lib32z1-dev libgl1-mesa-dev libxml2-utils xsltproc unzip fontconfig python3 rsync bc ccache lz4 openjdk-17-jdk
 git lfs install
command -v repo
free -h
df -h "${RUNNER_TEMP:-$HOME}"
echo 'Register a dedicated runner with label quantum-android in repository Settings > Actions > Runners. Do not use a personal machine for untrusted jobs.'
