.PHONY: lint test attribution prepush hooks update-skills

# Test deps are resolved per-run by uv, so there is no venv to create or refresh.
PYTEST = uv run --with pytest --with pyyaml pytest

# Linters run pinned and uninstalled, so a new default rule upstream cannot turn CI red.
MARKDOWNLINT = bunx markdownlint-cli2@0.24.0
RUFF = uv run --quiet --no-project --with ruff==0.17.2 ruff
SHELLCHECK = uv run --quiet --no-project --with shellcheck-py==0.11.0.1 shellcheck

# bin/lint-files picks each linter's files by shebang and skips upstream entries.
lint:
	$(MARKDOWNLINT) $$(bin/lint-files markdown)
	$(RUFF) check $$(bin/lint-files python)
	$(SHELLCHECK) $$(bin/lint-files shell)

# PYTHONDONTWRITEBYTECODE keeps pytest's assertion rewriter from leaving __pycache__
# inside a skill directory, which is symlinked whole into each harness.
test:
	PYTHONDONTWRITEBYTECODE=1 $(PYTEST) -q

# Run the same test and lint gates as CI before pushing.
prepush: test lint

# Activate the tracked hooks for this clone (safe to rerun).
hooks:
	git config core.hooksPath .githooks

# kura update replaces each skill with its pinned upstream copy, so the local
# fixes in patches/ are re-applied right after it. SKILL narrows the refresh.
update-skills:
	kura update --type skill $(SKILL)
	bin/apply-patches

# Rewrite the README's third-party table from skill-registry.json and licenses.json.
attribution:
	python3 bin/attribution
