# zsh-blood developer Makefile
#
# Thin wrappers around the pinned Blood toolchain and the Python oracle/ztst
# harnesses. CI (.github/workflows/ci.yml) runs the same underlying commands
# with BLOOD_JOBS=2; this file does not replace or modify tools/check.sh.
#
# Every variable below is overridable from the environment or the command line,
# for example:
#   make test BLOOD_JOBS=1
#   make oracle CANDIDATE=/usr/bin/zsh REFERENCE=/usr/bin/zsh
#   make ztst ZTST_FILES=A03,A07 ZSH_SOURCE_DIR=/path/to/zsh-5.9.3
#
# On the shared development host, serialize Blood commands with the flock
# wrapper documented in AGENTS.md and use BLOOD_JOBS=1.

BLOOD ?= blood
BLOOD_JOBS ?= 2

CANDIDATE ?= out/zsh-blood
REFERENCE ?= zsh
ZSH ?= /usr/bin/zsh
ZTST_FILES ?= A03

ORACLE_ARGS ?=
ZTST_ARGS ?=

# Blood's cache root and the zsh source tree for ztst are only exported when
# set, so an empty value never overrides the tools' own defaults.
ifneq ($(BLOOD_CACHE_DIR),)
export BLOOD_CACHE_DIR
endif
ifneq ($(ZSH_SOURCE_DIR),)
export ZSH_SOURCE_DIR
endif
export BLOOD_JOBS

.DEFAULT_GOAL := all

.PHONY: all help check test build oracle oracle-full ztst selfcheck check-sh parity clean

all: check test build ## Run blood check, blood test and the release build

help: ## List targets
	@grep -E '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) \
	  | awk -F'## ' '{ split($$1, a, ":"); printf "  %-12s %s\n", a[1], $$2 }'

check: ## blood check: type and ownership check across the workspace
	$(BLOOD) check

test: ## blood test: run every *_tests.blood block in the workspace
	$(BLOOD) test

build: ## Release build of app.main at $(CANDIDATE)
	$(BLOOD) build app.main --release -o $(CANDIDATE)

oracle: ## Quick differential corpus: $(CANDIDATE) vs $(REFERENCE)
	python3 tools/oracle.py --shell $(CANDIDATE) --oracle $(REFERENCE) --quick $(ORACLE_ARGS)

oracle-full: ## Full differential corpus: $(CANDIDATE) vs $(REFERENCE)
	python3 tools/oracle.py --shell $(CANDIDATE) --oracle $(REFERENCE) $(ORACLE_ARGS)

ztst: ## Upstream ztst files ($(ZTST_FILES)) against $(CANDIDATE)
	python3 tools/ztst.py --candidate $(CANDIDATE) --files $(ZTST_FILES) $(ZTST_ARGS)

selfcheck: ## Required CI oracle gate: harness self-check against real zsh
	python3 tools/oracle.py --shell $(ZSH) --oracle $(ZSH) --quick
	bash tools/check.sh $(ZSH)

check-sh: ## tools/check.sh against $(ZSH)
	bash tools/check.sh $(ZSH)

parity: ## Non-blocking candidate snapshot into reports/ (errors do not stop make)
	mkdir -p reports
	-python3 tools/oracle.py --shell $(CANDIDATE) --oracle $(ZSH) --json reports/parity-oracle.json
	-python3 tools/ztst.py --candidate $(CANDIDATE) --files $(ZTST_FILES) --json reports/parity-ztst.json

clean: ## Remove build output and generated reports
	rm -rf out reports
