"""ヒーロー写真を作る。観客のいる左奥をぼかし、横長に切り、撮影情報を消して縮小する。"""
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageOps
src, out, dbg = sys.argv[1], sys.argv[2], sys.argv[3]
K = 2560 / 1400  # 確認用の縮小画像の座標から、元の座標への倍率
im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
S = lambda *v: [round(x * K) for x in v]
mask = Image.new("L", im.size, 0)
d = ImageDraw.Draw(mask)
d.rectangle(S(0, 225, 445, 612), fill=255)      # 左奥の観客
d.rectangle(S(445, 300, 655, 436), fill=255)    # 中央奥の人
for box in [(40, 440, 142, 650), (116, 455, 240, 650), (316, 478, 445, 650), (190, 405, 244, 560)]:
    d.rectangle(S(*box), fill=0)                # 選手の体は残す
for box in [(58, 382, 122, 452), (142, 398, 208, 472), (355, 428, 415, 494), (196, 408, 240, 450)]:
    d.ellipse(S(*box), fill=0)                  # 選手の頭は残す
mask = mask.filter(ImageFilter.GaussianBlur(7))
blur = im.filter(ImageFilter.GaussianBlur(16))
res = Image.composite(blur, im, mask)
res = res.crop((0, 330, 2440, 1610))            # 横長に切る。右端の人と下の余白を外す
res = res.resize((2000, round(2000 * res.height / res.width)), Image.LANCZOS)
clean = Image.new("RGB", res.size); clean.paste(res)   # 撮影情報を持たない新しい画像にする
clean.save(out, "JPEG", quality=80, optimize=True, progressive=True)
clean.crop((0, 0, 900, 620)).save(dbg, "JPEG", quality=85)
print(clean.size)
