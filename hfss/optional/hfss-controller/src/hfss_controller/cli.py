import argparse
import json
import sys

from .config import config_from_args
from .context import context_bundle, inspect_runtime, refresh_context
from .doctor import run_doctor
from .errors import BridgeError
from .launcher import launch
from .lifecycle import (acquire_interactive, interactive_status,
                        release_interactive, request_transition)
from .result import expanded_result
from .session import resolve_session, session_info
from .task import task_status, wait_for_task
from .transport import submit_task


def _parser():
    parser = argparse.ArgumentParser(prog="hfss-controller")
    parser.add_argument("--config", dest="global_config", help="Controller YAML/JSON config")
    sub = parser.add_subparsers(dest="command")
    def command(name):
        value = sub.add_parser(name)
        value.add_argument(
            "--config",
            help="Controller YAML/JSON config; may also use HFSS_CONTROLLER_CONFIG",
        )
        return value
    command("doctor")
    command("launch")
    p = command("stop")
    p.add_argument("session")
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("resume")
    p.add_argument("session")
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("acquire-interactive")
    p.add_argument("session")
    p.add_argument("--owner", default="manual")
    p.add_argument("--ttl", type=float, default=600.0)
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("release-interactive")
    p.add_argument("session")
    p.add_argument("lease_id")
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("interactive-status")
    p.add_argument("session")
    p = command("session-info")
    p.add_argument("session")
    p = command("context")
    p.add_argument("session")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("inspect")
    p.add_argument("session")
    p.add_argument("target")
    p.add_argument("--match")
    p.add_argument("--with-doc", action="store_true")
    p.add_argument("--members", action="store_true")
    p.add_argument("--timeout", type=float, default=30.0)
    p = command("submit")
    p.add_argument("session")
    p.add_argument("script")
    p.add_argument("--mode", choices=("isolated", "persistent"))
    p.add_argument("--idempotency-key")
    p = command("status")
    p.add_argument("session")
    p.add_argument("task_id")
    p = command("wait")
    p.add_argument("session")
    p.add_argument("task_id")
    p.add_argument("--client-timeout", type=float, default=60.0)
    p = command("result")
    p.add_argument("session")
    p.add_argument("task_id")
    p.add_argument("--include-payload", action="store_true")
    return parser


def dispatch(args):
    config = config_from_args(args.config or args.global_config)
    if args.command == "doctor":
        return run_doctor(config)
    if args.command == "launch":
        return launch(config)
    if args.command == "stop":
        return request_transition(config, args.session, "stop", args.timeout)
    if args.command == "resume":
        return request_transition(config, args.session, "resume", args.timeout)
    if args.command == "acquire-interactive":
        return acquire_interactive(config, args.session, args.owner, args.ttl, args.timeout)
    if args.command == "release-interactive":
        return release_interactive(config, args.session, args.lease_id, args.timeout)
    if args.command == "interactive-status":
        return interactive_status(config, args.session)
    if args.command == "session-info":
        return session_info(config, args.session)
    if args.command == "context":
        return refresh_context(config, args.session, args.timeout) if args.refresh else context_bundle(config, args.session)
    if args.command == "inspect":
        return inspect_runtime(config, args.session, args.target, args.match, args.with_doc, args.members, args.timeout)
    directory, manifest = resolve_session(config, args.session)
    if args.command == "submit":
        mode = args.mode or config["relay"].get("default_namespace", "isolated")
        return submit_task(directory, manifest["session_id"], "script", request_source=args.script,
                           mode=mode, idempotency_key=args.idempotency_key)
    if args.command == "status":
        return task_status(directory, args.task_id)
    if args.command == "wait":
        return wait_for_task(directory, args.task_id, args.client_timeout)
    if args.command == "result":
        return expanded_result(directory, args.task_id, args.include_payload)
    raise AssertionError(args.command)


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        if not args.command:
            parser.error("a command is required")
        result = dispatch(args)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except BridgeError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False, indent=2, sort_keys=True))
        print("hfss-controller: %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except Exception as exc:
        value = {"ok": False, "error": {"code": "UNEXPECTED_BRIDGE_ERROR", "message": str(exc)}}
        print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))
        print("hfss-controller: unexpected error: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
