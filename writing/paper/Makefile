view: full
	@-zathura paper.pdf 2>/dev/null

full: bib pdf

bib:
	@# Update bibliography from Zotero (requires running Zotero instance)
	@curl -s "http://127.0.0.1:23119/better-bibtex/export?/library;name:My%20Library/collection/Cited%20in%20Paper.biblatex" > bibliography.bib.tmp 2>/dev/null; \
	if [ $$? -ne 0 ]; then \
		rm -f bibliography.bib.tmp; \
		echo "Fetching bibliography failed. Do you have a running Zotero instance?"; \
		echo "No changes have been made to bibliography.bib"; \
	else \
		mv -f bibliography.bib.tmp bibliography.bib; \
		echo "Bibliography updated."; \
	fi

pdf:
	@# Build PDF file using root marker so `style.typ` and various analytics files can be accessed
	@typst compile --root ../.. main.typ paper.pdf
	@echo "PDF compiled."

watch:
	@# Enables typst watch for the file
	@typst watch --root ../.. main.typ paper.pdf > /dev/null 2>&1
