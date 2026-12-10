# Third-Party Notices

What this repository uses at run time, at the versions `uv.lock` holds, and what it carries from others.

## Run-time dependencies

Installed with the toolkit, not copied into this repository. `task gen-notices` writes the table from `uv.lock`; the note in parentheses comes from `.tooling/repo/notice-notes.txt`.

<!-- generated:start -->
| lang | package | version | license | source |
|---|---|---|---|---|
| python | lxml | 6.1.3 | BSD-3-Clause | [link](https://lxml.de/) |
| python | pillow | 13.0.0 | MIT-CMU | [link](https://python-pillow.org) |
| python | python-pptx | 1.0.2 | MIT; MIT License | [link](https://github.com/scanny/python-pptx) |
| python | tomlkit | 0.15.3 | MIT | [link](https://github.com/python-poetry/tomlkit) |
| python | typing_extensions | 4.16.0 | PSF-2.0 | [link](https://github.com/python/typing_extensions) |
| python | xlsxwriter | 3.2.9 | BSD License; BSD-2-Clause (BSD-2-Clause, in the package's LICENSE.txt) | [link](https://github.com/jmcnamara/XlsxWriter) |
<!-- generated:end -->

## Carried in this repository

| what | from | license |
|---|---|---|
| The specimen deck of the project template (`specimen.pptx`) | the default template of python-pptx, changed | MIT, in [`third_party/python-pptx/LICENSE`](third_party/python-pptx/LICENSE) |

## Called, not carried

LibreOffice (MPL-2.0) and poppler (GPL) run as separate programs that the person installs.
