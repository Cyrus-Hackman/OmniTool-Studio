"""Image processing engine powered by Pillow."""

from pathlib import Path
from typing import Dict, Optional, Tuple

import humanize
from PIL import ExifTags, Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from src.core.file_safety import validate_input_file


def inspect_image(path: str) -> Dict:
    p = validate_input_file(path)
    with Image.open(p) as img:
        exif_data = {}
        raw_exif = img.getexif()
        if raw_exif:
            for k, v in raw_exif.items():
                tag = ExifTags.TAGS.get(k, str(k))
                exif_data[str(tag)] = str(v)[:160]
        return {
            "path": str(p),
            "name": p.name,
            "size_bytes": p.stat().st_size,
            "format": img.format or p.suffix.upper().lstrip("."),
            "mode": img.mode,
            "width": img.width,
            "height": img.height,
            "exif": exif_data,
        }


def _save_image(img: Image.Image, output_path: str, fmt: Optional[str] = None, quality: int = 85, strip_exif: bool = False):
    out_p = Path(output_path)
    target_fmt = (fmt or out_p.suffix.lstrip(".")).upper()
    if target_fmt == "JPG":
        target_fmt = "JPEG"

    if target_fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
        img = bg
    elif target_fmt == "JPEG" and img.mode != "RGB":
        img = img.convert("RGB")

    save_kwargs = {"optimize": True}
    if target_fmt in ("JPEG", "WEBP"):
        save_kwargs["quality"] = quality
    if not strip_exif and "exif" in img.info and target_fmt in ("JPEG", "WEBP", "TIFF"):
        save_kwargs["exif"] = img.info["exif"]

    img.save(output_path, format=target_fmt, **save_kwargs)


def process_image(
    input_path: str,
    output_path: str,
    target_fmt: Optional[str] = None,
    quality: int = 85,
    resize: Optional[Tuple[int, int]] = None,
    keep_aspect: bool = True,
    crop_box: Optional[Tuple[int, int, int, int]] = None,  # (left, top, right, bottom)
    rotate_deg: int = 0,
    flip_h: bool = False,
    flip_v: bool = False,
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    strip_exif: bool = False,
    watermark_text: str = "",
    watermark_pos: str = "bottom-right",
    watermark_opacity: float = 0.7,
) -> str:
    in_p = validate_input_file(input_path)
    in_size = in_p.stat().st_size

    with Image.open(in_p) as raw:
        img = ImageOps.exif_transpose(raw)
        img.load()
        # Use EXIF from the transposed image so the reset Orientation tag isn't reverted
        exif_blob = img.info.get("exif")

    if crop_box:
        l, t, r, b = crop_box
        l = max(0, min(l, img.width - 1))
        t = max(0, min(t, img.height - 1))
        r = max(l + 1, min(r, img.width))
        b = max(t + 1, min(b, img.height))
        img = img.crop((l, t, r, b))

    if rotate_deg:
        img = img.rotate(-rotate_deg, expand=True)
    if flip_h:
        img = ImageOps.mirror(img)
    if flip_v:
        img = ImageOps.flip(img)

    if resize and resize[0] > 0 and resize[1] > 0:
        if keep_aspect:
            img.thumbnail(resize, Image.Resampling.LANCZOS)
        else:
            img = img.resize(resize, Image.Resampling.LANCZOS)

    if abs(brightness - 1.0) > 0.01:
        img = ImageEnhance.Brightness(img).enhance(brightness)
    if abs(contrast - 1.0) > 0.01:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if abs(saturation - 1.0) > 0.01:
        img = ImageEnhance.Color(img).enhance(saturation)

    if watermark_text.strip():
        base = img.convert("RGBA")
        overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        font_size = max(16, int(min(base.width, base.height) * 0.04))
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
        except Exception:
            try:
                font = ImageFont.truetype("arial.ttf", font_size)
            except Exception:
                font = ImageFont.load_default(size=font_size)
        bbox = draw.textbbox((0, 0), watermark_text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        margin = max(12, font_size // 2)
        pos_map = {
            "top-left": (margin, margin),
            "top-right": (base.width - tw - margin, margin),
            "bottom-left": (margin, base.height - th - margin),
            "bottom-right": (base.width - tw - margin, base.height - th - margin),
            "center": ((base.width - tw) // 2, (base.height - th) // 2),
        }
        xy = pos_map.get(watermark_pos, pos_map["bottom-right"])
        alpha = int(max(0, min(255, watermark_opacity * 255)))
        draw.text((xy[0] + 1, xy[1] + 1), watermark_text, font=font, fill=(0, 0, 0, alpha // 2))
        draw.text(xy, watermark_text, font=font, fill=(255, 255, 255, alpha))
        img = Image.alpha_composite(base, overlay)

    if exif_blob and not strip_exif:
        img.info["exif"] = exif_blob

    _save_image(img, output_path, fmt=target_fmt, quality=quality, strip_exif=strip_exif)
    out_size = Path(output_path).stat().st_size
    pct = ((in_size - out_size) / in_size * 100.0) if in_size > 0 else 0.0
    return (
        f"{img.width}×{img.height} | "
        f"{humanize.naturalsize(in_size, binary=True)} → {humanize.naturalsize(out_size, binary=True)} ({pct:+.1f}%)"
    )
