# Stage 0: Setup

**Done 2026-10-10.** The goal was that anyone can clone this and run it without extra steps.

- Everything runs through one Makefile, and the Python packages are pinned in `requirements.txt`.
- I use Icarus Verilog 14.0 in WSL with Python 3.12. The default Python 3.14 doesn't work because the pinned torch and numpy have no builds for it.
- Generated files stay out of git unless they're small or a doc points to them.

## Did it work

Yes. I cloned it fresh into a new folder and a new venv, and `make test` and `make export` passed with no edits. `make golden` gave the exact same log as the committed one.

One catch: the model was already downloaded on my account, so a new machine would have to download it too.
