import argparse
import json
import shutil
import subprocess
import sys
import time

from . import __version__, acquire, free_vram, hold, queue, release


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        cut = argv.index("--")
        argv, command = argv[:cut], argv[cut + 1:]

    parser = argparse.ArgumentParser(prog="gpu-turn", description="One GPU, many processes, one at a time.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action, text in (("run", "wait for the GPU, run a command, release"),
                         ("acquire", "wait for the GPU on behalf of another process"),
                         ("release", "release the tickets of a process"),
                         ("status", "show who has the GPU and who is waiting")):
        p = sub.add_parser(action, help=text)
        p.add_argument("--gpu", type=int, default=0, help="GPU index (default: 0)")
        if action in ("run", "acquire"):
            p.add_argument("--name", help="label shown in the queue")
            p.add_argument("--vram", type=int, default=0, help="MB of VRAM that must be free to start")
            p.add_argument("--vram-timeout", type=int, default=600, help="seconds to wait for it, then start anyway")
        if action in ("acquire", "release"):
            p.add_argument("--pid", type=int, required=True)
        if action == "status":
            p.add_argument("--json", action="store_true")
    a = parser.parse_args(argv)

    if a.action == "run":
        if not command:
            parser.error("usage: gpu-turn run [options] -- command ...")
        # which() finds npx.cmd and similar; Windows Store aliases only work by bare name.
        executable = shutil.which(command[0]) or command[0]
        with hold(a.name or command[0], a.gpu, a.vram, a.vram_timeout):
            try:
                return subprocess.run([executable, *command[1:]]).returncode
            except FileNotFoundError:
                print(f"gpu-turn: command not found: {command[0]}", file=sys.stderr)
                return 127
    if a.action == "acquire":
        acquire(a.name or f"pid {a.pid}", a.pid, a.gpu, a.vram, a.vram_timeout)
    elif a.action == "release":
        release(a.pid, a.gpu)
    else:
        tickets, free = queue(a.gpu), free_vram(a.gpu)
        if a.json:
            print(json.dumps({"gpu": a.gpu, "free_vram_mb": free, "queue": tickets}))
            return 0
        if not tickets:
            print(f"GPU {a.gpu}: free")
        for i, t in enumerate(tickets):
            place = "RUNNING" if i == 0 else f"waiting {i}"
            print(f"{place:<10} {t['name']:<20} pid {t['pid']:<7} {time.time() - t['since']:.0f}s")
        if free is not None:
            print(f"free VRAM: {free} MB")
    return 0


def cli():
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    cli()
