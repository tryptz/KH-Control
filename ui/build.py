"""Joins the files in this folder into ../index.html, the single page the app shows. Run: python ui/build.py"""
import pathlib
UI = pathlib.Path(__file__).parent
read = lambda name: (UI / name).read_text("utf-8")

page = read("page.html")
for name in ("style.css", "scene.glsl", "app.js"):
    mark = "{{" + name + "}}"
    assert page.count(mark) == 1, name
    page = page.replace(mark, read(name))
(UI.parent / "index.html").write_text(page, "utf-8", newline="\n")
print("index.html:", len(page), "characters")
