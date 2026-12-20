#!/usr/bin/env bash
set -eo pipefail
workspace=${1:?Provide a dedicated AOSP workspace directory}
command -v repo >/dev/null
command -v git >/dev/null
[[ $(uname -m) == x86_64 ]] || { echo 'x86_64 Linux host required' >&2; exit 1; }
mkdir -p "$workspace"
cd "$workspace"
[[ ! -e .git ]] || { echo 'Use a dedicated workspace, not a Git checkout' >&2; exit 1; }
(( $(df -Pk . | awk 'NR==2 {print $4}') >= 500*1024*1024 )) || { echo 'At least 500 GiB free required for initial build' >&2; exit 1; }
repo init -u https://github.com/BlissOS/platform_manifest.git -b xylobium-x86 --git-lfs
repo sync -c --no-tags --no-clone-bundle -j4 --optimized-fetch
repo manifest -r -o quantum-source-lock.xml
export BLISS_BUILD_VARIANT=vanilla
source build/envsetup.sh
lunch bliss_x86_64_tablet-userdebug
m
