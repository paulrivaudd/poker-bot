# sources
BACKEND=backend
UV=uv run --directory $(BACKEND)

# configuration
HOST=127.0.0.1
PORT=5000


default:
	@echo 'no default target, please run `make <target-name>`'

# install / update the environment (runtime + dev tools)
install:
	uv sync --directory $(BACKEND)

# main development target
dev:
	$(MAKE) typecheck
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) check-format

# check type annotations (using the default tool)
typecheck:
	$(MAKE) typecheck-mypy

# check type annotations (using mypy)
typecheck-mypy:
	$(UV) mypy .

# check type annotations (using ty)
typecheck-ty:
	$(UV) ty check

# check all rules
lint:
	$(UV) ruff check .

# fix what can be fixed automatically
lint-fix:
	$(UV) ruff check --fix .

# run all tests
test:
	$(UV) pytest

# run all tests with a coverage report
test-cov:
	$(UV) pytest --cov --cov-report=term-missing

# check sources are formatted
check-format:
	$(UV) ruff format --check .

# reformat all sources
format:
	$(UV) ruff format .

# run the program (Flask API + front-end on http://$(HOST):$(PORT))
run:
	$(UV) flask --app app:create_app run --debug --host $(HOST) --port $(PORT)

.PHONY: default install
.PHONY: dev typecheck typecheck-mypy typecheck-ty lint lint-fix test test-cov check-format format
.PHONY: run