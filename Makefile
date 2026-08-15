clean:
	@echo "Removing python build files..."
	@find . -type d -name __pycache__ -exec rm -rf {} +
	@find . -type f -name '*.py[co]' -delete
	@echo "Done."
