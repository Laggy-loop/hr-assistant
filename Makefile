# HR assistant prototype — Makefile (BUILD-SPEC §14 M0)
# Logic lives in scripts/*.sh so targets work on any machine with make + bash.
# On Windows use Git Bash. `make down` stops the compose stack.

.PHONY: setup dev test eval demo down

setup:
	bash scripts/setup.sh

dev:
	bash scripts/dev.sh

test:
	bash scripts/test.sh

eval:
	bash scripts/eval.sh

demo:
	bash scripts/demo.sh

down:
	bash scripts/down.sh
