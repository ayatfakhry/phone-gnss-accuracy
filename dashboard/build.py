"""Build docs/index.html: one self-contained page (works offline and on GitHub Pages) from the result files.

Usage: python dashboard/build.py [output.html]
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import data  # noqa: E402
from phonegnss import __version__  # noqa: E402

PAGES = "https://ayatfakhry.github.io/phone-gnss-accuracy/"


def safe(text):
    return text.replace("</", "<\\/")


def render():
    d = data.load()
    html = (HERE / "template.html").read_text()
    for key, value in (
        ("__CSS__", (HERE / "style.css").read_text()),
        ("__APP__", safe((HERE / "app.js").read_text())),
        ("__DATA__", safe(json.dumps(d, separators=(",", ":"), allow_nan=False))),
        ("__REPO__", d["repo"]),
        ("__PAGES__", PAGES),
        ("__VERSION__", __version__),
    ):
        html = html.replace(key, value)
    return html


def build(out=None):
    out = Path(out) if out else HERE.parent / "docs" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render())
    return out


if __name__ == "__main__":
    if "--stdout" in sys.argv:
        sys.stdout.write(render())
    else:
        p = build(sys.argv[1] if len(sys.argv) > 1 else None)
        print(f"wrote {p} ({p.stat().st_size // 1024} KiB)")
