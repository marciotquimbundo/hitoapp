import io, sys, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

def cover(seed, side, detail):
    rng = np.random.default_rng(seed)
    def field(n):
        a = rng.random((n, n, 3)).astype('float32')
        bands = [Image.fromarray((a[:, :, c] * 255).astype('uint8')).resize((side, side), Image.BICUBIC) for c in range(3)]
        return np.stack([np.asarray(b, dtype='float32') for b in bands], 2)
    base = field(3) * .55 + field(6) * .35 + 12
    if detail:
        base = base + (field(max(8, side // 24)) - 128) * .10 + (field(max(8, side // 6)) - 128) * .06 + rng.normal(0, 2.0, (side, side, 1)).astype('float32')
    im = Image.fromarray(np.clip((base - 90) * 1.6 + 90, 0, 255).astype('uint8'))
    d = ImageDraw.Draw(im); u = side / 100
    ink = tuple(int(v) for v in rng.integers(0, 256, 3)); paper = tuple(int(v) for v in rng.integers(180, 256, 3))
    d.ellipse([18 * u, 26 * u, 82 * u, 90 * u], outline=ink, width=max(1, int(1.2 * u)))
    d.polygon([(50 * u, 30 * u), (78 * u, 78 * u), (22 * u, 78 * u)], outline=paper, width=max(1, int(.8 * u)))
    for i in range(11):
        x = 8 + i * 5; h = 3 + int(rng.integers(0, 4)); d.rectangle([x * u, 8 * u, (x + 3) * u, (8 + h) * u], fill=paper)
    for i in range(26):
        x = 8 + i * 2; d.rectangle([x * u, 17 * u, (x + 1.1) * u, (17 + 1 + int(rng.integers(0, 2))) * u], fill=ink)
    return im

def encode(im, kind):
    out = io.BytesIO()
    if kind == 'png': im.save(out, 'PNG')
    elif kind == 'progressive': im.save(out, 'JPEG', quality=90, progressive=True)
    elif kind == 'webp': im.save(out, 'WEBP', quality=88)
    else: im.save(out, 'JPEG', quality=90)
    return out.getvalue()

if __name__ == '__main__':
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for side in (500, 1000, 3000):
        for detail in (0, 1):
            for kind in ('baseline', 'progressive', 'png'):
                data = encode(cover(11, side, detail), kind)
                name = f'{side}-{"detailed" if detail else "smooth"}-{kind}.{"png" if kind == "png" else "jpg"}'
                (out / name).write_bytes(data); print(name, len(data))
