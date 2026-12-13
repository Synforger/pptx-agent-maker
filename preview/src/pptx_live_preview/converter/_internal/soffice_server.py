"""The convert server a resident soffice runs inside itself, on its own python.

`Resident` copies this file into the user profile of its soffice and starts soffice on it (= `serve`, named by a
script URL). It listens on a unix socket and turns the decks it is asked for into PDFs, one at a time, until it has
been idle for the time it was given, has done as many as it was given, or the preview that started it has gone.

⚠ **This file is not imported by the preview.** It is read as text and runs under LibreOffice's python, where
`uno` and `XSCRIPTCONTEXT` exist, so it takes nothing from the rest of the package and the rest of the package takes
nothing from it. Its settings come in the environment, named below.

The conversation, one line each way: the request is a JSON object `{"source": <path>, "target": <path>}`; the answer is
`ok`, or `error <why>`.
"""

import json
import os
import socket
import time

import uno
from com.sun.star.beans import PropertyValue

SOCKET_VARIABLE = "PPTX_LIVE_PREVIEW_SOCKET"
OWNER_VARIABLE = "PPTX_LIVE_PREVIEW_OWNER"
IDLE_VARIABLE = "PPTX_LIVE_PREVIEW_IDLE_SECONDS"
CONVERSIONS_VARIABLE = "PPTX_LIVE_PREVIEW_CONVERSIONS"

#: What `accept` waits before the loop looks at the clock and at the owner again.
LOOK_SECONDS = 1.0
#: How long a request may take to arrive once the connection is made.
REQUEST_SECONDS = 10.0
#: The filter `--convert-to pdf` picks for a presentation.
PDF_FILTER = "impress_pdf_Export"


def _property(name, value):
    found = PropertyValue()
    found.Name = name
    found.Value = value
    return found


def _is_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _convert(desktop, source, target):
    """Write `source` as a PDF at `target`; the answer to send."""
    try:
        document = desktop.loadComponentFromURL(uno.systemPathToFileUrl(source), "_blank", 0, (_property("Hidden", True),))
        if document is None:
            return "error LibreOffice could not open the deck"
        try:
            document.storeToURL(uno.systemPathToFileUrl(target), (_property("FilterName", PDF_FILTER),))
        finally:
            document.close(True)
    except Exception as reason:
        return "error " + " ".join(str(reason).split())[:400]
    return "ok"


def _answer(desktop, connection):
    """Read one request from `connection` and answer it."""
    connection.settimeout(REQUEST_SECONDS)
    with connection, connection.makefile("rw", encoding="utf-8") as stream:
        try:
            asked = json.loads(stream.readline())
            reply = _convert(desktop, asked["source"], asked["target"])
        except (OSError, ValueError, KeyError, TypeError):
            reply = "error the request could not be read"
        stream.write(reply + "\n")
        stream.flush()


def serve(*arguments):
    """Answer requests until idle, done with the conversions it was given, or left without its owner."""
    path = os.environ[SOCKET_VARIABLE]
    owner = int(os.environ[OWNER_VARIABLE])
    idle_seconds = float(os.environ[IDLE_VARIABLE])
    conversions_left = int(os.environ[CONVERSIONS_VARIABLE])
    desktop = XSCRIPTCONTEXT.getDesktop()  # noqa: F821 (given to a script by LibreOffice)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(path)
        server.listen(1)
        server.settimeout(LOOK_SECONDS)
        last_request = time.monotonic()
        while conversions_left > 0 and _is_alive(owner) and time.monotonic() - last_request < idle_seconds:
            try:
                connection, _ = server.accept()
            except socket.timeout:
                continue
            _answer(desktop, connection)
            conversions_left -= 1
            last_request = time.monotonic()
    finally:
        server.close()
        try:
            os.unlink(path)
        except OSError:
            pass


g_exportedScripts = (serve,)
