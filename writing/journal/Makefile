view: full
	zathura journal.pdf

full: bib pdf

bib:
	# Update bibliography from Zotero (requires running Zotero instance)
	curl "http://127.0.0.1:23119/better-bibtex/export?/library;name:My%20Library/collection/Cited%20in%20Journal.biblatex" > bibliography.bib

pdf:
	# Build PDF file
	typst compile main.typ journal.pdf
