# gpu-turn

[![tests](https://github.com/djalmanetojuridc-ai/gpu-turn/actions/workflows/tests.yml/badge.svg)](https://github.com/djalmanetojuridc-ai/gpu-turn/actions/workflows/tests.yml)

**One GPU, many processes, one at a time.** [Português](README.pt-BR.md)

Several terminals, scripts or AI coding agents share one graphics card. Two heavy jobs start together, VRAM runs out, and one dies halfway through. `gpu-turn` makes them wait for each other.

![Three jobs sharing one GPU](docs/demo.png)

- No server, no daemon, no dependencies: Python 3.11+ standard library.
- First come, first served, across unrelated processes.
- If a job crashes or is killed, its place is dropped and the next one starts.
- Can also wait for free VRAM, for programs that are outside the queue.
- Windows, Linux and macOS code paths. VRAM checks need `nvidia-smi`.

## Install

From a clone of this repository:

```
pip install .
```

## Use

Put it in front of any command:

```
gpu-turn run --name transcribe --vram 1500 -- python transcribe.py talk.mp4
gpu-turn status
```

The command's exit code is passed through.

In Python:

```python
import gpu_turn

with gpu_turn.hold("transcribe", vram=1500):
    run_model()
```

From a shell script that does several steps, tie the turn to the script's own process:

```powershell
gpu-turn acquire --name render --pid $PID
# ... several GPU steps ...
gpu-turn release --pid $PID
```

### With AI coding agents

Add one line to your `CLAUDE.md`, `AGENTS.md` or equivalent:

> Every command that uses the GPU runs through `gpu-turn run --name <what> -- <command>`. Check `gpu-turn status` before deciding a job is stuck.

## Options

| Option | Meaning |
| --- | --- |
| `--gpu N` | GPU index. Each GPU has its own queue. Default 0. It does not set `CUDA_VISIBLE_DEVICES`. |
| `--vram MB` | Free VRAM required to start. Default 0 (no check). |
| `--vram-timeout S` | Start anyway, with a warning, after this many seconds. Default 600. |
| `status --json` | Machine-readable queue. |
| `GPU_TURN_DIR` | Queue folder. Default: `gpu-turn` in the system temp folder. |

## How it works

Each job writes a numbered ticket file. The lowest number whose process is alive has the GPU. A short OS file lock protects changes to the queue, and the OS drops that lock if a process dies.

## Limits

- It is cooperative: it only orders jobs that go through it.
- One machine only. Do not put the queue folder on a network drive.
- All jobs must use the same queue folder. Different users may have different temp folders; set `GPU_TURN_DIR` then.
- A hung process that is still alive keeps its turn until you stop it.
- If the OS gives a dead job's process id to a new process, the old ticket stays until that process ends.
- Do not nest `hold` for the same GPU: the inner one waits for the outer one forever.

For clusters, priorities or many users, use a real scheduler such as Slurm.

## Tests

```
python -m unittest discover -s tests -v
```

## Background

Written with Claude Code for a 4 GB GTX 1650 shared by video renders, speech recognition and image upscaling started from parallel agent sessions.

MIT license.
