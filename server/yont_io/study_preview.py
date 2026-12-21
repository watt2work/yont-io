"""Render a scanned study's local web assets. The portal receives JSON, never a served HTML file."""

import base64
import io
import posixpath
import re
import zipfile
from html import escape
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from fastapi import HTTPException

IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
          ".webp": "image/webp", ".svg": "image/svg+xml", ".ico": "image/x-icon"}
ASSETS = {**IMAGES, ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
          ".woff": "font/woff", ".woff2": "font/woff2"}
TEXT = {".html", ".htm", ".txt", ".md", ".markdown", ".json", ".csv", ".css", ".js", ".mjs",
        ".ts", ".tsx", ".jsx", ".py", ".yaml", ".yml", ".toml", ".xml", ".svg", ".sql", ".vue"}
HTML = {".html", ".htm"}
MAX_SOURCE = 2 * 1024 * 1024
MAX_RENDER = 16 * 1024 * 1024
CSS_URL = re.compile(r"""url\(\s*(['"]?)([^)'"\s]+)\1\s*\)""", re.I)


class PreviewLimit(Exception):
    pass


def data_url(mime, data):
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")


class Page(HTMLParser):
    def __init__(self, archive, name):
        super().__init__(convert_charrefs=False)
        self.archive = archive
        self.members = {posixpath.normpath(entry.filename): entry for entry in archive.infolist() if not entry.is_dir()}
        self.name = name
        self.parts = []
        self.budget = MAX_RENDER
        self.style = False

    def resource(self, value, parent, trail=()):
        if not value or value.startswith(("#", "data:")):
            return value
        try:
            url = urlsplit(value)
        except ValueError:
            return ""
        if url.scheme or url.netloc or not url.path:
            return ""
        path = unquote(url.path)
        name = posixpath.normpath(posixpath.join(posixpath.dirname(parent), path)).lstrip("/")
        mime = ASSETS.get(PurePosixPath(name).suffix.lower())
        if not mime or name not in self.members or name in trail or len(trail) >= 6:
            return ""
        size = self.members[name].file_size
        if self.budget < 4 * ((size + 2) // 3) + 128:
            raise PreviewLimit
        data = self.archive.read(self.members[name])
        if mime == "text/css":
            data = self.css(data.decode("utf-8-sig", errors="replace"), name, (*trail, name)).encode()
        result = data_url(mime, data)
        self.budget -= len(result)
        if self.budget < 0:
            raise PreviewLimit
        return result + ("#" + url.fragment if url.fragment else "")

    def css(self, text, parent, trail=()):
        return CSS_URL.sub(lambda m: 'url("' + self.resource(m[2], parent, trail) + '")', text)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "base" or (tag == "meta" and "http-equiv" in values):
            return
        self.style = tag == "style" or self.style
        if not any(key in {"src", "href", "poster", "srcset", "style"} for key, _ in attrs):
            self.parts.append(self.get_starttag_text())
            return
        result = []
        for key, val in attrs:
            if key == "srcset":
                continue
            if val is not None:
                if key == "style":
                    val = self.css(val, self.name)
                elif key in {"src", "poster"} or (tag == "link" and key == "href"):
                    val = self.resource(val, self.name)
                elif tag == "a" and key == "href" and not val.startswith("#"):
                    val = "#"
            result.append(key if val is None else f'{key}="{escape(val, quote=True)}"')
        closing = "/>" if self.get_starttag_text().endswith("/>") else ">"
        self.parts.append("<" + tag + " " + " ".join(result) + closing)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.parts.append(self.css(data, self.name) if self.style else data)

    def handle_entityref(self, name):
        self.parts.append("&" + name + ";")

    def handle_charref(self, name):
        self.parts.append("&#" + name + ";")


def workspace(payload, selected=None):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files = [entry for entry in archive.infolist() if not entry.is_dir()]
        def priority(entry):
            path = PurePosixPath(entry.filename.lower())
            return (path.name not in {"index.html", "index.htm"}, path.suffix not in HTML,
                    path.suffix not in TEXT, len(path.parts), path.as_posix())

        entry = min(files, key=priority) if selected is None else next((e for e in files if e.filename == selected), None)
        if entry is None:
            raise HTTPException(404)
        name = entry.filename
        suffix = PurePosixPath(name).suffix.lower()
        result = {"files": [{"name": e.filename, "size": e.file_size} for e in files], "name": name,
                  "source": None, "document": None, "image": None, "limited": False}
        if suffix in TEXT and entry.file_size <= MAX_SOURCE:
            source = archive.read(entry).decode("utf-8-sig", errors="replace")
            result["source"] = source
            if suffix in HTML:
                page = Page(archive, name)
                try:
                    page.feed(source)
                    page.close()
                    result["document"] = "".join(page.parts)
                except (PreviewLimit, ValueError, AssertionError):
                    result["limited"] = True
        elif suffix in TEXT:
            result["limited"] = True
        if suffix in IMAGES and entry.file_size <= MAX_SOURCE:
            result["image"] = data_url(IMAGES[suffix], archive.read(entry))
        return result
