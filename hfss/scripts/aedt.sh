#!/usr/bin/env bash
set -e

if [[ "$#" -lt 2 ]]; then
    printf 'Usage: bash aedt.sh PROFILE {probe|launch|connect} ...\n' >&2
    exit 2
fi

profile=$1
shift
if [[ "$profile" != /* ]]; then
    profile="$PWD/$profile"
fi
# A profile is a trusted shell file supplied by the operator.
source "$profile"

: "${HFSS_INSTALL:?Set HFSS_INSTALL in the AEDT profile}"
: "${HFSS_PYTHON:?Set HFSS_PYTHON in the AEDT profile}"
export HFSS_INSTALL
export HFSS_SCRIPTENV_DIR="${HFSS_SCRIPTENV_DIR:-$HFSS_INSTALL/PythonFiles/DesktopPlugin}"
export HFSS_LAUNCHER="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"
export HFSS_CONNECT_STYLE="${HFSS_CONNECT_STYLE:-port}"
export LD_LIBRARY_PATH="$HFSS_INSTALL${HFSS_PYTHON_LIB:+:$HFSS_PYTHON_LIB}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec "$HFSS_PYTHON" -B "$script_dir/session.py" "$@"
