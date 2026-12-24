"""Individual note import/export helpers."""
from __future__ import annotations
import json
from pathlib import Path
from html import escape

def export_text(note: dict, path: Path):
    title = note['title'].strip()
    body = note['body']
    Path(path).write_text((title + '\n\n' if title else '') + body, encoding='utf-8')

def export_markdown(note: dict, path: Path, tasks: list[dict] = ()): 
    lines = []
    if note['title'].strip(): lines += ['# ' + note['title'].strip(), '']
    if note['body'].strip(): lines += [note['body'].rstrip(), '']
    for task in tasks: lines.append(f"- [{'x' if task['done'] else ' '}] {task['text']}")
    Path(path).write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')

def export_pdf(note: dict, path: Path, tasks: list[dict] = ()): 
    import cairo
    import gi
    gi.require_version('Pango', '1.0')
    gi.require_version('PangoCairo', '1.0')
    from gi.repository import Pango, PangoCairo
    surface = cairo.PDFSurface(str(path), 595, 842)
    ctx = cairo.Context(surface)
    text = (note['title'].strip() + '\n\n' if note['title'].strip() else '') + note['body']
    if tasks:
        text += '\n\n' + '\n'.join(('☑ ' if t['done'] else '☐ ') + t['text'] for t in tasks)
    layout = PangoCairo.create_layout(ctx)
    layout.set_width(515 * Pango.SCALE)
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_font_description(Pango.FontDescription('Sans 11'))
    y = 44
    remaining = text.splitlines() or ['']
    for line in remaining:
        layout.set_text(line, -1)
        _, height = layout.get_pixel_size()
        height = max(height, 17)
        if y + height > 800:
            ctx.show_page(); y = 44
        ctx.move_to(40, y)
        PangoCairo.show_layout(ctx, layout)
        y += height + 3
    surface.finish()

def import_text(path: Path) -> tuple[str, str]:
    text = Path(path).read_text(encoding='utf-8')
    return Path(path).stem, text
