ifeq ($(OS),Windows_NT)
PYTHON ?= python
else
PYTHON ?= python3
endif

.PHONY: dev test

dev: ## Install dependencies if needed, then start backend and frontend
	$(PYTHON) scripts/run.py dev

test: ## Run backend and frontend tests
	$(PYTHON) scripts/run.py test
