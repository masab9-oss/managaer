"""Picture -> beat matching with a local open-source vision model (CLIP), no API limits.

Every new picture is compared with every beat prompt still missing a picture; then ONE picture per beat is
chosen for the whole batch at once (Hungarian assignment), which fixes most look-alike mix-ups.
python3 clipmap.py --test 07,08,09 [model pretrained]  -> compare with Claude's maps, write nothing.
"""
import io
import json
import sys

import numpy as np
import open_clip
import torch
from PIL import Image
from scipy.optimize import linear_sum_assignment

import automap as A

MODELS = [("ViT-B-16", "laion2b_s34b_b88k"), ("ViT-L-14", "laion2b_s32b_b82k"),
          ("ViT-H-14", "laion2b_s32b_b79k"), ("ViT-SO400M-14-SigLIP", "webli")]


def load_test(eps):
    beats, truth = [], {}
    for e in eps:
        ep = json.loads(A.raw(f"long/ep{e}.json"))
        mp = json.loads(A.raw(f"long/ep{e}_map.json"))
        flat = [b for sc in ep["scenes"] for b in sc["beats"]]
        for i, b in enumerate(flat, 1):
            v = b.get("visual") or {}
            if v.get("type") == "ai" and "Kaaba as it was" not in v.get("prompt", "") and str(i) in mp:
                beats.append((f"{e}.{i}", v["prompt"]))
                truth[mp[str(i)] if isinstance(mp[str(i)], str) else mp[str(i)]["src"]] = f"{e}.{i}"
    ex = json.loads(A.raw("long/extra_pictures.json")).get("extras", [])
    pics = sorted(truth) + [p for p in ex if p.startswith("library/clips/2026121")]
    return beats, pics, truth


def scores(model_name, pre, pics, imgs, beats):
    model, _, preprocess = open_clip.create_model_and_transforms(model_name, pretrained=pre)
    tok = open_clip.get_tokenizer(model_name)
    model.eval()
    with torch.no_grad():
        I = torch.cat([model.encode_image(torch.stack([preprocess(imgs[p]) for p in pics[s:s + 16]]))
                       for s in range(0, len(pics), 16)])
        I = I / I.norm(dim=-1, keepdim=True)
        T = model.encode_text(tok([p for _, p in beats]))
        T = T / T.norm(dim=-1, keepdim=True)
    return (I @ T.T).float().numpy()


def assign(S):
    r, c = linear_sum_assignment(-S)
    out = {}
    for i, j in zip(r, c):
        row = S[i]
        best_other = np.max(np.delete(row, j)) if row.size > 1 else 0
        col = S[:, j]
        best_other_pic = np.max(np.delete(col, i)) if col.size > 1 else 0
        out[i] = (j, float(row[j] - best_other), float(row[j] - best_other_pic), bool(row.argmax() == j))
    return out


def main():
    eps = sys.argv[sys.argv.index("--test") + 1].split(",")
    beats, pics, truth = load_test(eps)
    imgs = {p: Image.open(io.BytesIO(A.raw(p))).convert("RGB") for p in pics}
    print(f"{len(pics)} pictures ({len(truth)} with a known beat), {len(beats)} beats")
    total, per = None, []
    for name, pre in MODELS:
        try:
            S = scores(name, pre, pics, imgs, beats)
        except Exception as e:  # noqa: BLE001
            print(name, "failed", type(e).__name__, str(e)[:100])
            continue
        S = (S - S.mean()) / S.std()
        total = S if total is None else total + S
        a = assign(S)
        per.append({i: j for i, (j, *_r) in a.items()})
        right = sum(1 for i, j in per[-1].items() if truth.get(pics[i]) == beats[j][0])
        print(f"{name}: one-per-beat {right}/{len(truth)}")
    A_ = assign(total)
    ens = {i: j for i, (j, *_r) in A_.items()}
    right = sum(1 for i, j in ens.items() if truth.get(pics[i]) == beats[j][0])
    print(f"ENSEMBLE ({len(per)} models): one-per-beat {right}/{len(truth)}")
    for need_top1 in (False, True):
        agree = [i for i, j in ens.items() if all(p_.get(i) == j for p_ in per) and (not need_top1 or int(total[i].argmax()) == j)]
        ok = sum(1 for i in agree if truth.get(pics[i]) == beats[ens[i]][0])
        bad = [f"{pics[i][-14:-4]}->{beats[ens[i]][0]} (is {truth.get(pics[i], 'extra')})" for i in agree
               if truth.get(pics[i]) != beats[ens[i]][0]]
        print(f"ALL MODELS AGREE{' + top1' if need_top1 else ''}: placed {len(agree)}, right {ok}, wrong {bad}")


if __name__ == "__main__":
    main()
