"""Animated statistics on a page (issue.json "stats").

Bakes two images for the page: the page without the animated numbers/rings (bg) and,
optionally, the picture that stands in front of a number (front). The browser draws the
numbers and rings in SVG between the two, in the page's own coordinates (PDF points).
"""
import fitz
from PIL import Image


def _pix(p, z, alpha=False):
    pix = p.get_pixmap(matrix=fitz.Matrix(z, z), alpha=alpha)
    return Image.frombytes('RGBA' if alpha else 'RGB', (pix.width, pix.height), pix.samples)


def build(pdf, spec, out_dir, rel, hi_w, page_w, log=print):
    out_dir.mkdir(parents=True, exist_ok=True)
    n = spec['page']; pi = n - 1
    page = fitz.open(pdf)[pi]
    z = hi_w / page.rect.width
    small = lambda im: im.resize((page_w, round(page_w * im.height / im.width)), Image.LANCZOS)

    # the page without the rings and numbers (two passes: line-art removal applies to every rect of a pass)
    p = fitz.open(pdf)[pi]
    for r in spec.get('clear_art', []): p.add_redact_annot(fitz.Rect(r))
    if spec.get('clear_art'):
        p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=fitz.PDF_REDACT_TEXT_NONE)
    for r in spec.get('clear_text', []): p.add_redact_annot(fitz.Rect(r))
    if spec.get('clear_text'):
        p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE, text=fitz.PDF_REDACT_TEXT_REMOVE)
    bg = small(_pix(p, z))
    bg.save(out_dir / f's{n:02d}-bg.webp', 'WEBP', quality=86, method=6)
    out = {'page': n, 'bg': f'{rel}/s{n:02d}-bg.webp', 'w': page.rect.width, 'h': page.rect.height,
           'rings': spec.get('rings', []), 'nums': spec.get('nums', [])}

    if spec.get('front'):   # the picture in front of a number: its true outline from a transparent render
        q = fitz.open(pdf)[pi]
        q.add_redact_annot(q.rect)
        q.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, text=fitz.PDF_REDACT_TEXT_REMOVE)
        al = small(_pix(q, z, alpha=True)).getchannel('A')
        W, H = bg.size; s = W / page.rect.width
        x0, y0, x1, y1 = [max(0, round(v * s)) for v in spec['front']]
        x1, y1 = min(W, x1), min(H, y1)
        fr = bg.crop((x0, y0, x1, y1)).convert('RGBA'); fr.putalpha(al.crop((x0, y0, x1, y1)))
        fr.save(out_dir / f's{n:02d}-front.webp', 'WEBP', quality=88, method=6, alpha_quality=95)
        out['front'] = [x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H, f'{rel}/s{n:02d}-front.webp']
    log(f'إحصاءات متحركة: صفحة {n}')
    return out
