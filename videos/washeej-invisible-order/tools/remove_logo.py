#!/usr/bin/env python3
"""Remove third-party logos (e.g. a laptop-lid logo) from a generated clip: track each spot and inpaint it every frame.
usage: python3 tools/remove_logo.py in.mp4 out.mp4 "cx,cy,r" ["cx,cy,r" ...] [--static]     (coords on the FIRST frame of in.mp4)
Tracking: median KLT flow of features in a ring around the spot (translation), re-seeded as features are lost.
Run it on the raw generated clip, before tools/post_wan.sh."""
import cv2, numpy as np, sys, subprocess, tempfile, os
src, out = sys.argv[1], sys.argv[2]
STATIC = "--static" in sys.argv   # object doesn't move (camera locked): skip tracking
spots = [np.array([float(v) for v in s.split(',')]) for s in sys.argv[3:] if not s.startswith("--")]
cap = cv2.VideoCapture(src); fps = cap.get(cv2.CAP_PROP_FPS) or 16; W, H = int(cap.get(3)), int(cap.get(4))
tmp = tempfile.mkdtemp(); wr = cv2.VideoWriter(os.path.join(tmp, 'o.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), fps, (W, H))
ok, f = cap.read(); pg = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
def seed(g, c, r):
    m = np.zeros(g.shape, np.uint8); cv2.circle(m, (int(c[0]), int(c[1])), int(r * 4), 255, -1); cv2.circle(m, (int(c[0]), int(c[1])), int(r * 1.3), 0, -1)
    return cv2.goodFeaturesToTrack(g, 80, 0.001, 3, mask=m)
pts = [seed(pg, s[:2], s[2]) for s in spots]; n = 0
while ok:
    mask = np.zeros((H, W), np.uint8)
    for s in spots: cv2.circle(mask, (int(s[0]), int(s[1])), int(s[2]), 255, -1)
    f = cv2.inpaint(f, mask, 7, cv2.INPAINT_TELEA)
    # soften the patch edge so the fill blends into the brushed-metal gradient
    blur = cv2.GaussianBlur(f, (0, 0), 2.5); soft = cv2.GaussianBlur(mask, (0, 0), 3)[..., None] / 255.0
    f = (f * (1 - soft) + blur * soft).astype(np.uint8)
    wr.write(f); n += 1
    ok, nf = cap.read()
    if not ok: break
    g = cv2.cvtColor(nf, cv2.COLOR_BGR2GRAY)
    for i, s in enumerate(spots if not STATIC else []):
        p = pts[i]
        if p is not None and len(p) >= 4:
            q, st, _ = cv2.calcOpticalFlowPyrLK(pg, g, p, None, winSize=(21, 21), maxLevel=3)
            good = st[:, 0] == 1
            if good.sum() >= 4:
                s[:2] += np.median((q[good] - p[good]).reshape(-1, 2), axis=0); pts[i] = q[good].reshape(-1, 1, 2)
        if pts[i] is None or len(pts[i]) < 15: pts[i] = seed(g, s[:2], s[2])
    pg = g; f = nf
wr.release()
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(tmp, 'o.mp4'), "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", out], check=True)
print("wrote", out, n, "frames")
