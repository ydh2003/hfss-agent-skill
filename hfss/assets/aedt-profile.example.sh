# Copy to a private file on the target Linux server. Paths are examples.
# HFSS_INSTALL is the directory containing this build's ansysedt executable.
HFSS_INSTALL='/opt/AnsysEM/v241/Linux64'
# A site wrapper can set the site's AEDT runtime and license environment.
HFSS_LAUNCHER="$HFSS_INSTALL/ansysedt"
HFSS_SCRIPTENV_DIR="$HFSS_INSTALL/PythonFiles/DesktopPlugin"
HFSS_PYTHON="$HFSS_INSTALL/commonfiles/CPython/3_10/linx64/Release/python/bin/python3.10"
HFSS_PYTHON_LIB="${HFSS_PYTHON%/bin/*}/lib"
# Use host-port for a ScriptEnv whose Connect requires machine and port.
HFSS_CONNECT_STYLE='port'
# Load any required site-provided environment here.
