"""从首页示意图裁剪视觉素材到 web/src/assets/img/。

示意图中的照片为 AI 生成图(设计文档注明"原型使用占位图,后期替换"),
本脚本即"后期替换"动作:把 hero 展馆背景、AI 芯片、三张技术卡照片、
机器人吉祥物、侧边栏城市剪影一次性裁出,供前端直接引用。

用法: server/.venv/Scripts/python web/scripts/crop_mockup.py
坐标以相对比例定义,便于示意图日后更换更高分辨率版本时直接复用。
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]  # D:/code/Innovation
MOCKUP = ROOT / "docs" / "AI技术展用户端界面示意图.png"
OUT = ROOT / "web" / "src" / "assets" / "img"

# (文件名, 左, 上, 右, 下) —— 相对整图比例
REGIONS = {
    # 展馆实景:标题文字右侧、搜索框上方
    "hero-hall.jpg": (0.618, 0.000, 1.000, 0.244),
    # 发光 AI 芯片(含深色底,前端用 screen 混合融入 hero;右缘避开标题文字)
    "hero-chip.png": (0.176, 0.010, 0.344, 0.239),
    # 三张技术卡照片(左缘内缩避开烤入的序号角标,四边内缩避开烤入的圆角)
    "tech-t001.jpg": (0.200, 0.431, 0.343, 0.580),
    "tech-t002.jpg": (0.200, 0.627, 0.343, 0.771),
    "tech-t003.jpg": (0.200, 0.808, 0.343, 0.952),
    # 机器人吉祥物(右下对话卡内,避开左侧烤入文案与卡片圆角)
    "mascot.png": (0.895, 0.830, 0.980, 0.975),
    # 侧边栏城市剪影(slogan 文字下方)
    "skyline.png": (0.000, 0.771, 0.137, 1.000),
    # 侧边栏六边形 logo(含发光效果,配合 screen 混合融入深色侧边栏)
    "logo.png": (0.036, 0.028, 0.102, 0.115),
}

JPEG_QUALITY = 90


def main() -> None:
    image = Image.open(MOCKUP).convert("RGB")
    width, height = image.size
    OUT.mkdir(parents=True, exist_ok=True)

    for name, (l, t, r, b) in REGIONS.items():
        box = (round(l * width), round(t * height), round(r * width), round(b * height))
        crop = image.crop(box)
        target = OUT / name
        if target.suffix == ".jpg":
            crop.save(target, quality=JPEG_QUALITY)
        else:
            crop.save(target)
        print(f"{name}: {crop.size[0]}x{crop.size[1]} -> {target}")


if __name__ == "__main__":
    main()
