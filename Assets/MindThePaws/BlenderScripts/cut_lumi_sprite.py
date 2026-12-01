"""
Mind the Paws — decupează Lumi (vederea FRONT) din planșa de referință și scoate fundalul gri,
ca s-o punem în joc ca „sticker” 2D (billboard) pe norul ei 3D.

  python cut_lumi_sprite.py <referinta.png/.webp> <iesire.png>

Fundalul e gri aproape uniform: estimăm culoarea lui pe margini, iar alfa = cât de diferit e pixelul de fundal
(cu tranziție moale), DOAR în regiunea conectată la margini (flood fill) — așa ochii / liniile din interior rămân opace,
iar aripile translucide devin semi-transparente, ca în desen. Culoarea e „dezamestecată” de gri (fără halou).
"""
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

src, dst = sys.argv[1], sys.argv[2]
im = Image.open(src).convert("RGB")
W, H = im.size
# vederea FRONT = prima treime; fără eticheta „FRONT” de jos
crop = im.crop((0, 0, int(W * 0.362), int(H * 0.885)))      # puțin peste o treime: aripa dreaptă întreagă
a = np.asarray(crop).astype(np.float32)
h, w, _ = a.shape

# culoarea fundalului: mediană pe margini, cu un gradient vertical ușor (fundalul nu e perfect uniform)
rows_bg = np.median(a[:, :10, :], axis=1)                     # (h, 3) — doar marginea stângă (sigur fundal)
bg = np.repeat(rows_bg[:, None, :], w, axis=1)
d = np.sqrt(((a - bg) ** 2).sum(axis=2))

# regiunea de fundal conectată la margini (pixeli foarte apropiați de gri)
# fundal = gri: foarte aproape de culoarea fundalului SAU nesaturat (umbra de sub tălpi, golurile dintre brațe/picioare);
# părul mentă și pielea sunt saturate, deci rămân
sat = a.max(axis=2) - a.min(axis=2)
low = (np.arange(h)[:, None] > h * 0.55) & np.ones((1, w), bool)        # jumătatea de jos (fără păr)
near = (d < 12.0) | (low & (sat < 12.0) & (d < 70.0))
seen = np.zeros((h, w), bool)
q = deque()
for x in range(w):
    for y in (0, h - 1):
        if near[y, x] and not seen[y, x]:
            seen[y, x] = True; q.append((y, x))
for y in range(h):
    for x in (0, w - 1):
        if near[y, x] and not seen[y, x]:
            seen[y, x] = True; q.append((y, x))
while q:
    y, x = q.popleft()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = y + dy, x + dx
        if 0 <= ny < h and 0 <= nx < w and near[ny, nx] and not seen[ny, nx]:
            seen[ny, nx] = True; q.append((ny, nx))

# alfa: fundalul = DOAR regiunea conectată la margini; personajul rămâne complet opac.
# Pe contur: tranziție moale de 1–2 px (după distanța de culoare), ca să nu fie zimțat și fără halou gri.
bgmask = seen
grown = np.asarray(Image.fromarray((bgmask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
edge = grown & ~bgmask                                          # inelul de pixeli de lângă fundal
alpha = np.where(bgmask, 0.0, 1.0)
alpha = np.where(edge, np.clip((d - 8.0) / 30.0, 0.35, 1.0), alpha)
alpha = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))).astype(np.float32) / 255.0
alpha = np.where(bgmask & (alpha < 0.5), 0.0, alpha)

# resturile umbrei de sub tălpi (gri, nesaturat) din ultimele rânduri
foot = (np.arange(h)[:, None] > h * 0.93) & (sat < 22.0)
alpha = np.where(foot, 0.0, alpha)

# dezamestecare: culoarea „curată” (fără griul de fundal amestecat în margini / aripi)
al = np.clip(alpha, 1e-3, 1.0)[..., None]
fg = np.clip((a - (1.0 - al) * bg) / al, 0, 255)
fg = np.where(alpha[..., None] > 0.97, a, fg)                  # interiorul: culorile originale, neatinse
fg = np.where(alpha[..., None] > 0.02, fg, 0)

rgba = np.concatenate([fg, (alpha * 255.0)[..., None]], axis=2).astype(np.uint8)
out = Image.fromarray(rgba, "RGBA")
bb = out.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
pad = 6
out = out.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(w, bb[2] + pad), min(h, bb[3] + pad)))
out.save(dst)
print("sprite:", dst, out.size)
