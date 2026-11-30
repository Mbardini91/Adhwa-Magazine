"""Page-open reveal layers ("reveal": true in issue.json).

For every page we render three states of the same PDF page:
  B = background only (vector art kept, text + images removed)
  I = B + images            F = the full page
and cut the page into element groups (photos, photo+caption, paragraphs, headings).
Each group becomes a transparent WebP that, stacked over B, rebuilds the page exactly —
so in the browser the elements can dissolve in one after another and the last frame
is pixel-identical to the normal page image.
"""
import io
import numpy as np
import fitz
from PIL import Image, ImageFilter


def _render(doc_path, pi, z, strip_text=False, strip_images=False):
    d = fitz.open(doc_path); p = d[pi]
    if strip_text or strip_images:
        p.add_redact_annot(p.rect)
        p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE if strip_images else fitz.PDF_REDACT_IMAGE_NONE,
                           graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                           text=fitz.PDF_REDACT_TEXT_REMOVE if strip_text else fitz.PDF_REDACT_TEXT_NONE)
    pix = p.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
    return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)


def _grow(r, m):
    return fitz.Rect(r.x0 - m, r.y0 - m, r.x1 + m, r.y1 + m)


def page_groups(page):
    """element groups in page points: [{'rect', 'kind': 'img'|'txt'|'mix', 'big'}]"""
    R = page.rect; A = R.width * R.height
    imgs = []
    for m in page.get_image_info():
        r = fitz.Rect(m['bbox']) & R
        if r.is_empty or r.width < 4 or r.height < 4: continue
        imgs.append(r)
    # merge images that mostly overlap (stacked cut-outs, masks)
    merged = []
    for r in sorted(imgs, key=lambda r: -r.width * r.height):
        for k, q in enumerate(merged):
            i = r & q
            if not i.is_empty and i.width * i.height > .5 * min(r.width * r.height, q.width * q.height):
                merged[k] = q | r; break
        else:
            merged.append(fitz.Rect(r))
    small = [k for k, r in enumerate(merged) if r.width * r.height <= .22 * A]
    # every word: a caption under a small photo joins that photo, otherwise it stays with its paragraph
    G = {('i', k): {'rect': fitz.Rect(r), 'img': True, 'txt': False, 'big': r.width * r.height > .22 * A} for k, r in enumerate(merged)}
    for w in page.get_text('words'):
        r = fitz.Rect(w[:4]) & R
        if r.is_empty: continue
        key = ('b', w[5])
        for k in small:
            q = merged[k]
            cx = (r.x0 + r.x1) / 2
            if q.x0 - 22 <= cx <= q.x1 + 22 and -2 <= r.y0 - q.y1 <= 30:
                key = ('i', k); break
        g = G.setdefault(key, {'rect': fitz.Rect(r), 'img': False, 'txt': True, 'big': False})
        g['rect'] |= r; g['txt'] = True
    # paragraphs that touch become one element
    keys = list(G); par = {k: k for k in keys}
    def f(k):
        while par[k] != k: k = par[k]
        return k
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if a[0] == 'b' and b[0] == 'b' and _grow(G[a]['rect'], 3).intersects(_grow(G[b]['rect'], 3)): par[f(a)] = f(b)
    M = {}
    for k in keys:
        g = G[k]; m = M.setdefault(f(k), {'rect': fitz.Rect(g['rect']), 'img': False, 'txt': False, 'big': False})
        m['rect'] |= g['rect']; m['img'] |= g['img']; m['txt'] |= g['txt']; m['big'] |= g['big']
    G = M
    out = []
    for g in G.values():
        out.append({'rect': g['rect'], 'kind': 'mix' if g['img'] and g['txt'] else 'img' if g['img'] else 'txt', 'big': g['big']})
    # reading order: big pictures first, then rows top → bottom, right → left (Arabic)
    band = R.height * .05
    out.sort(key=lambda g: (0 if g['big'] else 1, round(g['rect'].y0 / band), -g['rect'].x1))
    return out


def build(doc_path, out_dir, rel, hi_w, page_w, log=print, only=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob('*.webp'): f.unlink()
    doc = fitz.open(doc_path)
    pages = {}
    total = 0
    for pi in range(len(doc)):
        n = pi + 1; page = doc[pi]
        if only and n not in only: continue
        z = hi_w / page.rect.width
        size = None
        def small(im):
            return im.resize((page_w, round(page_w * im.height / im.width)), Image.LANCZOS)
        F = small(_render(doc_path, pi, z)); B = small(_render(doc_path, pi, z, True, True)); I = small(_render(doc_path, pi, z, True, False))
        W, H = F.size; s = W / page.rect.width
        f, b, i_ = (np.asarray(x).astype(np.int16) for x in (F, B, I))
        dI = np.abs(i_ - b).max(2) > 6          # what the photos add
        dT = np.abs(f - i_).max(2) > 6          # what the text adds
        groups = page_groups(page)
        owner = np.full((H, W), -1, np.int16)
        # smaller groups win where boxes overlap (text on a photo, captions)
        order = sorted(range(len(groups)), key=lambda k: -groups[k]['rect'].width * groups[k]['rect'].height)
        for k in order:
            g = groups[k]; r = _grow(g['rect'], 2)
            x0, y0, x1, y1 = max(0, int(r.x0 * s)), max(0, int(r.y0 * s)), min(W, int(np.ceil(r.x1 * s))), min(H, int(np.ceil(r.y1 * s)))
            m = (dI | dT)[y0:y1, x0:x1] if g['kind'] != 'img' else dI[y0:y1, x0:x1]
            sub = owner[y0:y1, x0:x1]; sub[m] = k
        rest = (dI | dT) & (owner < 0)
        if rest.sum() > 40:
            groups.append({'rect': None, 'kind': 'mix', 'big': False}); owner[rest] = len(groups) - 1
        els = []
        for k, g in enumerate(groups):
            m = owner == k
            if m.sum() < 30: continue
            mi = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
            bb = mi.getbbox()
            if not bb: continue
            src = I if g['kind'] == 'img' else F
            crop = src.crop(bb).convert('RGBA'); crop.putalpha(mi.crop(bb))
            name = f'e{n:02d}-{len(els) + 1:02d}.webp'
            crop.save(out_dir / name, 'WEBP', quality=84, method=6, alpha_quality=90)
            x0, y0, x1, y1 = bb
            els.append([round(x0 / W, 5), round(y0 / H, 5), round((x1 - x0) / W, 5), round((y1 - y0) / H, 5), f'{rel}/{name}'])
        if not els: continue
        B.save(out_dir / f'b{n:02d}.webp', 'WEBP', quality=82, method=6)
        pages[n] = {'bg': f'{rel}/b{n:02d}.webp', 'els': els}
        total += len(els)
    log(f'طبقات الظهور المتتالي: {len(pages)} صفحة · {total} عنصر')
    return pages
