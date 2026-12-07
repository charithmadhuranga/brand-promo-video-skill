# How to add your assets

```
my-brand/
├── brand/
│   ├── brand.json        ← brand name, @handle, website, colours, call to action
│   ├── logo.png          ← transparent PNG, optional
│   └── fonts/            ← your .ttf/.otf fonts, optional
├── music/                ← a track used by every product, optional
└── products/
    └── 01-linen-shirt/   ← one folder per product
        ├── product.json  ← name, material, description, price, 2–4 short features, CTA
        ├── music/        ← THE track for this product (.mp3 / .wav / .m4a)
        ├── photos/       ← product + on-model photos
        ├── packaging/    ← box, bag, tags, unboxing photos
        └── clips/        ← short video clips (.mp4 / .mov)
```

Checklist per product
- 4–12 photos, at least 1080 px on the short side. Vertical (portrait) photos fill a
  9:16 frame best; landscape photos are shown on a blurred background.
- 1–6 clips of 3–20 s each: on-model movement, fabric close-ups, the product being
  used, unboxing. Shoot vertical (9:16) at 1080p or 4K; 60 fps gives smoother slow motion.
- 1–3 packaging photos for the unboxing beat and the end card.
- One music file you have the rights to use (licensed, royalty-free or your own).
- product.json: only real facts. The videos never invent discounts or claims.

Then run:  `promo.py check my-brand`  →  `promo.py analyze my-brand`  → write/approve scripts →
`promo.py render my-brand`. Videos land in `output/<product>/<variant>/`.
