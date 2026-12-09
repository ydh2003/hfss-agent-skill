"""Launch or inspect a selected Linux AEDT session through the installed ScriptEnv."""

import argparse
import importlib
import json
import os
from pathlib import Path
import runpy
import socket
import sys


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("expected a TCP port in 1..65535")
    return port


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def script_env():
    folder = Path(os.environ["HFSS_SCRIPTENV_DIR"]).resolve(strict=True)
    sys.path.insert(0, str(folder))
    module = importlib.import_module("ScriptEnv")
    if Path(module.__file__).resolve().parent != folder:
        raise RuntimeError("ScriptEnv was loaded from a different installation")
    if not callable(getattr(module, "Connect", None)):
        raise RuntimeError("this ScriptEnv runtime does not provide Connect")
    if not callable(getattr(module, "Release", None)):
        raise RuntimeError("this ScriptEnv runtime does not provide Release")
    return module


def report(**fields):
    print("HFSS_SESSION=" + json.dumps(fields, ensure_ascii=True), flush=True)


def listening_sockets(proc_net, port):
    for name in ("tcp", "tcp6"):
        table = proc_net / name
        if name == "tcp6" and not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            address, hex_port = fields[1].split(":")
            if fields[3] == "0A" and int(hex_port, 16) == port:
                yield address, fields[9]


def process_start_ticks(process):
    if process.stat().st_uid != os.geteuid():
        raise RuntimeError("the selected AEDT PID belongs to another user")
    stat = (process / "stat").read_text()
    return int(stat.rsplit(")", 1)[1].split()[19])


def verify_listener(process, port):
    sockets = set()
    for fd in (process / "fd").iterdir():
        try:
            sockets.add(os.readlink(fd))
        except FileNotFoundError:
            continue
    for address, inode in listening_sockets(process / "net", port):
        # Linux /proc encodes loopback and wildcard addresses in host order.
        local = address in {
            "0100007F",
            "00000000",
            "00000000000000000000000001000000",
            "00000000000000000000000000000000",
            "0000000000000000FFFF00000100007F",
        }
        if local and "socket:[{}]".format(inode) in sockets:
            return
    raise RuntimeError("the selected PID does not own a local listener on this port")


def launch(args):
    if any(listening_sockets(Path("/proc/net"), args.port)):
        raise RuntimeError("the selected TCP port already has a listener")
    launcher = os.environ["HFSS_LAUNCHER"]
    command = [launcher, "-grpcsrv", str(args.port)]
    if args.non_graphical:
        command.append("-ng")
    os.execv(launcher, command)


def connect(module, args):
    process = Path("/proc") / str(args.pid)
    start_ticks = process_start_ticks(process)
    if args.start_ticks is not None and start_ticks != args.start_ticks:
        raise RuntimeError("the selected PID was reused or the session was restarted")
    verify_listener(process, args.port)

    style = os.environ.get("HFSS_CONNECT_STYLE", "port")
    if style == "port":
        module.Connect(args.port)
    elif style == "host-port":
        module.Connect("127.0.0.1", args.port)
    else:
        raise ValueError("HFSS_CONNECT_STYLE must be port or host-port")

    try:
        desktop = globals()["oDesktop"]  # ScriptEnv sets this in __main__.
        if int(desktop.GetProcessID()) != args.pid or process_start_ticks(process) != start_ticks:
            raise RuntimeError("ScriptEnv returned a different AEDT process")
        install = Path(os.environ["HFSS_INSTALL"]).resolve(strict=True)
        exe_dir = Path(str(desktop.GetExeDir())).resolve(strict=True)
        if exe_dir != install:
            raise RuntimeError("AEDT executable directory differs from the selected profile")

        project = desktop.GetActiveProject()
        design = project.GetActiveDesign() if project is not None else None
        project_name = str(project.GetName()) if project is not None else None
        design_name = str(design.GetName()) if design is not None else None
        if args.project is not None and project_name != args.project:
            raise RuntimeError("the active project differs from --project")
        if args.design is not None and design_name != args.design:
            raise RuntimeError("the active design differs from --design")

        report(
            action="connect",
            hostname=socket.gethostname(),
            pid=args.pid,
            start_ticks=start_ticks,
            port=args.port,
            version=str(desktop.GetVersion()),
            exe_dir=str(exe_dir),
            project=project_name,
            design=design_name,
        )
        if args.script is not None:
            runpy.run_path(
                str(args.script),
                init_globals={
                    "oDesktop": desktop,
                    "oAnsoftApplication": globals().get("oAnsoftApplication"),
                },
            )
    finally:
        module.Release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("probe", help="import the selected ScriptEnv without starting AEDT")
    start = commands.add_parser("launch", help="run AEDT in the foreground with a gRPC port")
    start.add_argument("--port", required=True, type=port_number)
    start.add_argument("--non-graphical", action="store_true")
    attach = commands.add_parser("connect", help="inspect a selected gRPC PID and optionally run a script")
    attach.add_argument("--port", required=True, type=port_number)
    attach.add_argument("--pid", required=True, type=positive_int)
    attach.add_argument("--start-ticks", type=positive_int)
    attach.add_argument("--project", help="expected active project")
    attach.add_argument("--design", help="expected active design")
    attach.add_argument("--script", type=Path, help="trusted Python script on the AEDT host")
    args = parser.parse_args()
    if args.command is None:
        parser.error("choose probe, launch, or connect")

    if args.command == "launch":
        launch(args)
        return

    module = script_env()
    if args.command == "probe":
        report(action="probe", script_env=module.__file__, python=sys.executable)
        return

    if args.script is not None:
        if args.start_ticks is None:
            parser.error("--script requires --start-ticks from a successful connect")
        args.script = args.script.resolve(strict=True)
    connect(module, args)


if __name__ == "__main__":
    try:
        main()
    except (ImportError, KeyError, OSError, RuntimeError, ValueError) as exc:
        print("HFSS error: " + str(exc), file=sys.stderr)
        sys.exit(1)
