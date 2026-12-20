# Generated documentation site

Run the generator from the repository root:

~~~bash
forever docs --output docs/site
forever docs --output docs/site --check
~~~

The generator writes deterministic Markdown pages:

- index.md — project overview and links;
- tour.md — beginner language tour;
- standard-library.md — curated built-in function reference;
- tooling.md — CLI, editor and compiler tooling;
- SUMMARY.md — navigation for Markdown site publishers.

The generator uses only the Python standard library. Check mode compares exact generated content and does not modify files. No network calls, timestamps or environment-dependent content are included.

The output is Markdown source for a static documentation publisher. This milestone does not include an HTML theme, search index, API extraction from docstrings, versioned publishing pipeline or interactive playground.