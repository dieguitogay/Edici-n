import onnxruntime as ort, numpy as np, glob, sys, os
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
s = ort.InferenceSession('/tmp/claude-0/s/073540964432/scratchpad/models/modnet.onnx', providers=['CPUExecutionProvider'])
files = sorted(glob.glob(src + '/*.png'))
W, H = 768, 1344
for f in files:
    im = Image.open(f).convert('RGB')
    x = np.asarray(im.resize((W, H), Image.BICUBIC), np.float32) / 255.0
    x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[None]
    a = s.run(None, {'input': x})[0][0, 0]
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize(im.size, Image.BICUBIC).save(os.path.join(dst, os.path.basename(f)))
print('done', len(files))
