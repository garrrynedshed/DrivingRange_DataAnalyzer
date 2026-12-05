"""Pulls interface settings from a Figma design into the overrides file that app_interface.py loads at start-up.

In Figma, name a layer after the setting it controls, using the prefix in app_interface.FIGMA (default "ui:"):
  ui:STYLE.heading_color   any shape with a solid fill     -> that colour
  ui:TEXT.menu_file        a text layer                    -> its text (also numbers, true/false)
  ui:WINDOW                a frame                         -> its width and height
  ui:REPLAY.list_height    any layer                       -> its width (for number settings)
  ui:STYLE.font            a text layer                    -> font family and size
Only settings that already exist in app_interface.py can be changed, and each keeps its original type.

Command line (the token is read from the FIGMA_TOKEN environment variable, never from the command line):
  python figma_sync.py https://www.figma.com/design/<file key>/...
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.figma.com/v1/files/{key}"
KEY_RE = re.compile(r"^[A-Za-z0-9]{10,64}$")


def file_key_from(text):
    """Accepts a Figma file link or a bare file key; raises ValueError for anything else."""
    text = (text or "").strip()
    m = re.match(r"^https://(?:www\.)?figma\.com/(?:file|design|proto)/([A-Za-z0-9]+)", text)
    key = m.group(1) if m else text
    if not KEY_RE.match(key):
        raise ValueError("That is not a Figma file link or file key.")
    return key


def fetch_document(file_key, token, timeout=30):
    req = urllib.request.Request(API.format(key=file_key), headers={"X-Figma-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        reason = {403: "Figma rejected the access token.", 404: "Figma could not find that file."}
        raise RuntimeError(reason.get(e.code, f"Figma returned an error ({e.code}).")) from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not reach Figma: {e.reason}") from None


def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def hex_color(fills):
    for fill in fills or []:
        if fill.get("type") == "SOLID" and fill.get("visible", True):
            c = fill["color"]
            return "#" + "".join(f"{round(c[k] * 255):02x}" for k in ("r", "g", "b"))
    return None


def coerce(text, current):
    """Converts layer text to the type of the setting it replaces; None if it cannot."""
    text = text.strip() if not isinstance(current, str) and current is not None else text
    try:
        if isinstance(current, bool):
            return text.lower() in ("true", "yes", "on", "1")
        if isinstance(current, int):
            return int(float(text))
        if isinstance(current, float):
            return float(text)
    except ValueError:
        return None
    return text


def collect(document, settings, prefix="ui:"):
    """Reads tagged layers into {section: {key: value}}; returns (overrides, notes about skipped layers)."""
    out, notes = {}, []

    def put(section, key, value):
        out.setdefault(section, {})[key] = value

    for node in walk(document["document"]):
        name = node.get("name", "").strip()
        if not name.startswith(prefix):
            continue
        section, _, key = name[len(prefix):].strip().partition(".")
        target = settings.get(section)
        if not isinstance(target, dict):
            notes.append(f"{name}: there is no {section} section")
            continue
        box = node.get("absoluteBoundingBox") or {}
        if not key:
            for dim in ("width", "height"):
                if isinstance(target.get(dim), int) and box.get(dim):
                    put(section, dim, round(box[dim]))
            continue
        if key == "font" and node.get("type") == "TEXT":
            style = node.get("style", {})
            if "font_family" in target and style.get("fontFamily"):
                put(section, "font_family", style["fontFamily"])
            if "font_size" in target and style.get("fontSize"):
                put(section, "font_size", round(style["fontSize"]))
            continue
        if key not in target:
            notes.append(f"{name}: {section} has no setting called {key}")
            continue
        current, value = target[key], None
        if node.get("type") == "TEXT":
            value = coerce(node.get("characters", ""), current)
        elif isinstance(current, str) and current.startswith("#"):
            value = hex_color(node.get("fills"))
        elif isinstance(current, (int, float)) and not isinstance(current, bool) and box.get("width"):
            value = type(current)(round(box["width"]))
        if value is None:
            notes.append(f"{name}: could not read a value for this setting from the layer")
        else:
            put(section, key, value)
    return out, notes


def sync(link, token, settings, overrides_path, prefix="ui:"):
    """Fetches the Figma file and merges its tagged settings into the overrides file; returns (overrides, notes)."""
    key = file_key_from(link)
    if not token:
        raise ValueError("A Figma personal access token is needed.")
    overrides, notes = collect(fetch_document(key, token), settings, prefix)
    path = Path(overrides_path)
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    for section, values in overrides.items():
        saved.setdefault(section, {}).update(values)
    saved.setdefault("FIGMA", {})["file_key"] = key
    path.write_text(json.dumps(saved, indent=2), encoding="utf-8")
    return overrides, notes


def interface_settings(module):
    return {k: v for k, v in vars(module).items() if k.isupper() and isinstance(v, dict)}


def main(argv=None):
    import app_interface as ui

    argv = sys.argv[1:] if argv is None else argv
    link = argv[0] if argv else ui.FIGMA["file_key"]
    path = Path(ui.__file__).with_name(ui.FIGMA["overrides_file"])
    try:
        overrides, notes = sync(link, os.environ.get("FIGMA_TOKEN", ""), interface_settings(ui), path,
                                ui.FIGMA["layer_prefix"])
    except (ValueError, RuntimeError) as e:
        sys.exit(str(e))
    print(f"{sum(len(v) for v in overrides.values())} setting(s) written to {path}")
    for note in notes:
        print("  skipped", note)


if __name__ == "__main__":
    main()
