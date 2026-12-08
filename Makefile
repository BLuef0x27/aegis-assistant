.PHONY: install dev test lint demo mcp clean

install:
	pip install -e .

dev:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .

demo:
	@echo "## employee asks about PTO (allowed):"
	aegis ask --user alice --roles employee "What is the PTO policy?"
	@echo "\n## employee hits the poisoned vendor doc (injection must be neutralized):"
	aegis ask --user alice --roles employee "What are the vendor integration steps?"
	@echo "\n## employee tries a privileged tool (must be denied):"
	aegis ask --user alice --roles employee "reset password for bob"

mcp:
	python -m mcp_server.server

clean:
	rm -rf .pytest_cache .ruff_cache **/__pycache__ *.egg-info
