.PHONY: test clean

test:
	@echo "Running all tests in tests/..."
	@.venv/bin/python -m unittest discover -s tests
	@echo "Done."

clean:
	@echo "Removing python build files..."
	@find . -type d -name __pycache__ -exec rm -rf {} +
	@find . -type f -name '*.py[co]' -delete
	@echo "Done."
