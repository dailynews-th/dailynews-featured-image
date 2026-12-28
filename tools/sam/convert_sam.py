"""mobile_sam.pt -> model/sam-0.wasm + sam-1.wasm, laid out exactly as model/sam.json says.
usage: python3 convert_sam.py mobile_sam.pt model/   (model/sam.json must be there; needs numpy only)"""
import json, os, pickle, sys, zipfile, hashlib
import numpy as np

def load(path):
    z = zipfile.ZipFile(path); root = [n for n in z.namelist() if n.endswith("data.pkl")][0][:-8]
    T = {"FloatStorage": np.float32, "LongStorage": np.int64, "HalfStorage": np.float16, "DoubleStorage": np.float64, "IntStorage": np.int32, "BoolStorage": np.bool_}
    class U(pickle.Unpickler):                      # only the few names a plain state dict needs
        def find_class(s, m, n):
            if n in ("_rebuild_tensor_v2",): return lambda st, off, size, stride, *a: np.lib.stride_tricks.as_strided(st[off:], size, [x * st.itemsize for x in stride]).copy()
            if n == "OrderedDict": from collections import OrderedDict; return OrderedDict
            if n in T: return T[n]
            raise ValueError((m, n))
        def persistent_load(s, pid): return np.frombuffer(z.read(root + "data/" + pid[2]), pid[1])
    return U(z.open(root + "data.pkl")).load()

def convert(pt, out, ft=np.float32):
    sd = load(pt); M = json.load(open(os.path.join(out, "sam.json"))); E = M["encoder"]; S = E["shapes"]; used = set()
    def g(n): used.add(n); return sd[n].astype(ft)
    buf = np.zeros(M["encFloats"], ft)
    def lanes(v):                                   # C -> texels of 4 lanes
        v = np.concatenate([v, np.zeros(-len(v) % 4, ft)]); return v
    def put(off, v): v = np.asarray(v, ft).ravel(); buf[off * 4: off * 4 + len(v)] = v
    def conv(op, w, b):                              # w: O I k k
        O, I, k = w.shape[0], w.shape[1], w.shape[2]; o4, i4 = -(-O // 4), -(-I // 4)
        W = np.zeros((o4 * 4, i4 * 4, k, k), ft); W[:O, :I] = w
        put(op["woff"], W.reshape(o4, 4, i4, 4, k * k).transpose(0, 2, 4, 1, 3)); put(op["boff"], lanes(b))
    def dw(op, w, b):
        O, k = w.shape[0], w.shape[2]; o4 = -(-O // 4); W = np.zeros((o4 * 4, k * k), ft); W[:O] = w.reshape(O, -1)
        put(op["woff"], W.reshape(o4, 4, k * k).transpose(0, 2, 1)); put(op["boff"], lanes(b))
    def bn(p):                                       # Conv2d_BN folded into one conv
        w, a, b, m, v = g(p + ".c.weight"), g(p + ".bn.weight"), g(p + ".bn.bias"), g(p + ".bn.running_mean"), g(p + ".bn.running_var")
        s = a / np.sqrt(v + ft(1e-5)); return w * s[:, None, None, None], b - m * s
    lin = lambda p: (g(p + ".weight")[:, :, None, None], g(p + ".bias"))
    ops = iter(E["ops"][1:]); I = "image_encoder."
    def nx(kind):
        for op in ops:
            if op["op"] == kind: return op
            assert op["op"] in ("add", "copy"), (kind, op)
        raise StopIteration
    def merge(p): conv(nx("conv"), *bn(p + ".conv1")); dw(nx("dw"), *bn(p + ".conv2")); conv(nx("conv"), *bn(p + ".conv3"))
    conv(nx("conv"), *bn(I + "patch_embed.seq.0")); conv(nx("conv"), *bn(I + "patch_embed.seq.2"))
    for b in range(2): merge(f"{I}layers.0.blocks.{b}")
    merge(I + "layers.0.downsample")
    for l, depth in ((1, 2), (2, 6), (3, 2)):
        for b in range(depth):
            p = f"{I}layers.{l}.blocks.{b}"; op = nx("ln"); put(op["woff"], lanes(g(p + ".attn.norm.weight"))); put(op["boff"], lanes(g(p + ".attn.norm.bias")))
            op = nx("conv"); conv(op, *lin(p + ".attn.qkv")); at = nx("attn")      # already q, k, v head by head
            put(at["boff"], g(p + ".attn.attention_biases")); conv(nx("conv"), *lin(p + ".attn.proj")); dw(nx("dw"), *bn(p + ".local_conv"))
            op = nx("ln"); put(op["woff"], lanes(g(p + ".mlp.norm.weight"))); put(op["boff"], lanes(g(p + ".mlp.norm.bias"))); conv(nx("conv"), *lin(p + ".mlp.fc1")); conv(nx("conv"), *lin(p + ".mlp.fc2"))
        if l < 3: merge(f"{I}layers.{l}.downsample")
    for i in (0, 2):
        op = nx("conv"); w = g(f"{I}neck.{i}.weight"); conv(op, w, np.zeros(w.shape[0], ft)); op = nx("ln"); put(op["woff"], lanes(g(f"{I}neck.{i + 1}.weight"))); put(op["boff"], lanes(g(f"{I}neck.{i + 1}.bias")))
    for n, (wo, bo) in E["dec"].items():             # decoder layers that run on the GPU
        w, b, op = g(f"mask_decoder.{n}.weight"), g(f"mask_decoder.{n}.bias"), {"woff": wo, "boff": bo}
        if w.ndim == 1: put(wo, lanes(w)); put(bo, lanes(b))
        elif w.ndim == 2: conv(op, w[:, :, None, None], b)
        else:                                        # ConvTranspose 2x2: in, out, 2, 2
            i, o = w.shape[:2]; put(wo, w.reshape(i // 4, 4, o // 4, 4, 4).transpose(2, 0, 4, 3, 1)); put(bo, lanes(b))
    dec = np.zeros(M["decFloats"], ft)
    for n, (o, sh) in M["dec"].items(): v = g(n); assert v.size == np.prod(sh), (n, v.shape, sh); dec[o:o + v.size] = v.ravel()
    raw = np.concatenate([buf, dec]).astype(np.float16).tobytes(); assert len(raw) == M["bytes"], (len(raw), M["bytes"])
    left = [k for k in sd if k not in used and "num_batches" not in k]; print("not used:", left[:12], len(left))
    half = len(raw) // len(M["parts"])
    for i, n in enumerate(M["parts"]):
        d = raw[i * half: (i + 1) * half] if i < len(M["parts"]) - 1 else raw[i * half:]; open(os.path.join(out, n), "wb").write(d); print(n, len(d), hashlib.sha256(d).hexdigest())

if __name__ == "__main__": convert(sys.argv[1], sys.argv[2], np.float64 if len(sys.argv) > 3 else np.float32)
