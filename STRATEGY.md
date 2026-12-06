# STRATEGY.md — Draw the Cutest Puppy

## The idea
One puppy, one focal point, one unexpected scene: a golden puppy so small it
sits inside an oversized porcelain teacup, peeking out with oversized glossy
eyes, a drop of milk foam on its nose, one tiny paw raised in a wave. The
teacup is the joke and the frame at once — it makes the puppy look smaller,
younger, and instantly "aww", and no generic puppy portrait has it.

## Why this wins the jury (in the jury's own order)
1. **Cute from code** — every pixel is a computed shape (custom supersampled
   rasterizer + PNG encoder, stdlib only); nothing pasted, no photo.
2. **Aww at first glance** — huge sparkly eyes, floppy ears, foam drop on the
   nose, tongue peeking. The viewer gets the joke in under a second.
3. **Craft** — warm vanilla/honey palette, soft rim light, steam curls, saucer
   shadow, clean composition: puppy dead centre, pastel background, nothing
   competing with the face.
4. **Originality** — the teacup + foam-drop + cross-eyed glance at its own
   nose is a scene, not a portrait. (Lesson from Kitten Showdown: a merely
   cute animal loses; it needs one unexpected little scene.)
5. **Theme fit** — unmistakably a cute puppy, drawn to be cute, not explained.

## Anti-patterns avoided
- No flat clip-art puppy with no character (eyes have highlights + catchlights).
- No clutter: one puppy, one cup, one saucer, plain pastel background.
- No blind submit: the render is visually QA'd, polished in at least 2 rounds,
  and the final pick is the variant that reads "aww" at first glance.

## Technical notes
- `main.py` is dependency-free (stdlib `zlib` + `struct` only) so the sealed
  sandbox runs it with zero install risk.
- Output: 1024×1024 PNG, well under the 1 MiB gate.
