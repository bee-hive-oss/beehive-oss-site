#!/bin/sh
# Single entry point for Bee Hive OSS site proofs.
#
# Runs tests/check_site.py against the static site in this repository.
# Python 3 is required. If node is on PATH, the checker also runs
# node --check on the site JavaScript.
#
# Usage:
#   ./check.sh        prove the site files
#   ./check.sh --help print this help
#
# No container is required. Do not add npm or other build steps.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
cd "$ROOT"

usage() {
	sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
	case "$arg" in
		-h|--help)
			usage
			exit 0
			;;
		*)
			echo "unknown option: $arg" >&2
			usage >&2
			exit 2
			;;
	esac
done

if ! command -v python3 >/dev/null 2>&1; then
	echo "python3 is required to run ./check.sh" >&2
	exit 2
fi

echo "==> tests/check_site.py"
exec python3 "$ROOT/tests/check_site.py"
