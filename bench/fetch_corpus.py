"""Fetch multilingual revision fixtures with wikipedia-corpus-fetch, then prose.

Run with ~/deck/m/skills/.venv/bin/python. Generated data stays in bench/data.
The Chinese prose is rendered by MediaWiki with variant=zh-hant; raw Chinese
wikitext is mixed-variant and is deliberately NOT used as Traditional Chinese.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import urllib.request

LANGUAGES = ("en", "el", "ko", "zh", "ja")
TITLES = ("Earth", "Cat")


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current = None
        self.paragraphs = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.current = []
        if tag in ("sup", "style", "script"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("sup", "style", "script"):
            self.skip = max(0, self.skip - 1)
        if tag == "p" and self.current is not None:
            text = " ".join("".join(self.current).split())
            if text:
                self.paragraphs.append(text)
            self.current = None

    def handle_data(self, data):
        if self.current is not None and not self.skip:
            self.current.append(data)


def get_rendered(language, revision):
    params = dict(action="parse", format="json", formatversion="2",
                  oldid=revision, prop="text", disableeditsection="1")
    if language == "zh":
        params["variant"] = "zh-hant"
    url = f"https://{language}.wikipedia.org/w/api.php?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={
        "User-Agent": "unicoder-utf8-benchmark/1.0 (Wikipedia corpus research)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.load(response)
            if "error" in payload:
                raise RuntimeError(payload["error"])
            return payload, url
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path,
                        default=Path.home() / "deck/m/skills/wiki/wikipedia-corpus-fetch")
    args = parser.parse_args()
    data = Path(__file__).resolve().parent / "data"
    raw = data / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    texts = {language: [] for language in LANGUAGES}
    sources = {language: [] for language in LANGUAGES}
    for title in TITLES:
        bundle_path = raw / f"{title.lower()}.json"
        if not bundle_path.exists():
            subprocess.run([sys.executable, str(args.skill_dir / "scripts/fetch_wikipedia_revisions.py"),
                            "--title", title, "--languages", ",".join(LANGUAGES),
                            "--count", "1", "--output", str(bundle_path)], check=True)
        subprocess.run([sys.executable, str(args.skill_dir / "scripts/convert_wikipedia_json_to_fixtures.py"),
                        "--input", str(bundle_path), "--output-dir", str(data / "fixtures"),
                        "--article-slug", title.lower()], check=True)
        bundle = json.loads(bundle_path.read_text())
        if bundle["warnings"]:
            raise RuntimeError(bundle["warnings"])
        for language in LANGUAGES:
            result = bundle["results"][language]
            revision = result["revisions"][0]
            rendered_path = raw / f'{language}-{revision["revid"]}-rendered.json'
            if rendered_path.exists():
                rendered = json.loads(rendered_path.read_text())
                url = rendered["request_url"]
            else:
                rendered, url = get_rendered(language, revision["revid"])
                rendered["request_url"] = url
                rendered_path.write_text(json.dumps(rendered, ensure_ascii=False))
            paragraphs = Paragraphs()
            if language == "zh" and 'lang="zh-Hant"' not in rendered["parse"]["text"]:
                raise RuntimeError("MediaWiki did not return Traditional Chinese")
            paragraphs.feed(rendered["parse"]["text"])
            prose = "\n\n".join(paragraphs.paragraphs) + "\n"
            if len(prose) < 500:
                raise RuntimeError(f"Insufficient prose: {language} {title}")
            texts[language].append(prose)
            sources[language].append(dict(title=bundle["resolved_titles"][language],
                revid=revision["revid"], timestamp=revision["timestamp"],
                render_url=url, bytes=len(prose.encode())))
            print(f'{language}: {title}: {len(prose.encode())} bytes', flush=True)
    manifest = {"license": "Wikipedia text: CC BY-SA, https://en.wikipedia.org/wiki/Wikipedia:Copyrights",
                "method": "HTML paragraph text from revision-pinned MediaWiki parse; references removed; whitespace normalized; zh rendered with variant=zh-hant",
                "corpora": {}}
    for language, articles in texts.items():
        text = "\n".join(articles)
        content = text.encode("utf-8")
        name = "zh-hant" if language == "zh" else language
        (data / f"{name}.txt").write_bytes(content)
        widths = [sum(len(char.encode()) == width for char in text) for width in range(1, 5)]
        manifest["corpora"][name] = dict(bytes=len(content), codepoints=len(text),
            codepoints_by_utf8_width=widths, ascii_byte_fraction=widths[0] / len(content),
            sha256=hashlib.sha256(content).hexdigest(), sources=sources[language])
    (data.parent / "corpus-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
