"""Draws the textures for EggHunt's materials, as seamless PNG images, with numpy.

Run from the project folder:
    uv run python assets/sources/materials/make_textures.py

It writes assets/materials/<name>/<name>.png for each texture below. Each texture tiles without seams, and
covers the size in meters its material's file gives (see the materials' JSON files). The same seed always
draws the same textures. Noise is made seamless by shaping random noise in the frequency domain.
"""

import struct
import zlib
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[3]
MATERIAL_FOLDER = PROJECT / "assets" / "materials"
SEED = 7


def main() -> None:
    """Draw every texture and save it in its material's folder."""

    rng = np.random.default_rng(SEED)
    textures = {
        "oak_planks": planks(rng, (0.78, 0.6, 0.4), rows=8),
        "dark_planks": planks(rng, (0.42, 0.27, 0.16), rows=8),
        "white_tiles": tiles(rng, (0.92, 0.91, 0.88), (0.62, 0.62, 0.6), count=2),
        "gray_tiles": tiles(rng, (0.55, 0.56, 0.57), (0.35, 0.35, 0.36), count=2),
        "wallpaper_stripes": stripes(rng, (0.86, 0.83, 0.74), (0.74, 0.79, 0.72)),
        "wallpaper_dots": dots(rng, (0.82, 0.86, 0.9), (0.66, 0.72, 0.8)),
        "grass": grass(rng),
        "oak": grain(rng, (0.76, 0.6, 0.42)),
        "walnut": grain(rng, (0.4, 0.27, 0.17)),
    }
    for name, image in textures.items():
        folder = MATERIAL_FOLDER / name
        folder.mkdir(parents=True, exist_ok=True)
        save_png(folder / f"{name}.png", image)


def periodic_noise(rng: np.random.Generator, size: int, blur_x: float, blur_y: float) -> np.ndarray:
    """Return seamless noise from -1 to 1, smoothed more along an axis the larger its blur (in pixels)."""

    frequencies_y = np.fft.fftfreq(size)[:, None]
    frequencies_x = np.fft.fftfreq(size)[None, :]
    shape = np.exp(-((frequencies_x * blur_x) ** 2 + (frequencies_y * blur_y) ** 2) * 2 * np.pi**2)
    noise = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * shape))

    return noise / np.abs(noise).max()


def colored(color: tuple[float, float, float], shade: np.ndarray) -> np.ndarray:
    """Return an image of a color, made lighter or darker by a shade (0 keeps the color, -0.2 darkens it a fifth)."""

    return np.clip(np.array(color)[None, None, :] * (1 + shade[:, :, None]), 0, 1)


def planks(rng: np.random.Generator, color: tuple[float, float, float], rows: int, size: int = 1024) -> np.ndarray:
    """Wooden floor planks running along x, each its own shade, with grain and dark seams between them."""

    row_height = size // rows
    y, x = np.mgrid[0:size, 0:size]
    row = y // row_height
    # Each row is split into two planks, its seam at a random spot, so seams don't line up.
    seam_at = rng.integers(0, size, rows)
    plank = (row * 2 + ((x - seam_at[row]) % size >= size // 2)).astype(int)
    plank_shade = rng.uniform(-0.12, 0.12, rows * 2)[plank]

    shade = plank_shade + 0.12 * periodic_noise(rng, size, 60, 3) + 0.04 * periodic_noise(rng, size, 4, 1)
    seams = (y % row_height < 2) | (((x - seam_at[row]) % (size // 2)) < 2)
    shade = np.where(seams, -0.45, shade)

    return colored(color, shade)


def tiles(
    rng: np.random.Generator,
    color: tuple[float, float, float],
    grout: tuple[float, float, float],
    count: int,
    size: int = 512,
) -> np.ndarray:
    """Square tiles, count along each side, each its own faint shade, with grout lines between them."""

    tile_size = size // count
    y, x = np.mgrid[0:size, 0:size]
    tile = (y // tile_size) * count + x // tile_size
    shade = rng.uniform(-0.03, 0.03, count * count)[tile] + 0.02 * periodic_noise(rng, size, 6, 6)
    image = colored(color, shade)
    lines = (y % tile_size < 3) | (x % tile_size < 3)
    image[lines] = grout

    return image


def stripes(
    rng: np.random.Generator, color: tuple[float, float, float], stripe: tuple[float, float, float], size: int = 512
) -> np.ndarray:
    """Wallpaper with upright stripes, four to a texture, on a faintly mottled ground."""

    x = np.mgrid[0:size, 0:size][1]
    image = colored(color, 0.02 * periodic_noise(rng, size, 4, 4))
    image[(x % (size // 4)) < size // 10] = stripe

    return image


def dots(
    rng: np.random.Generator, color: tuple[float, float, float], dot: tuple[float, float, float], size: int = 512
) -> np.ndarray:
    """Wallpaper with small dots on a staggered grid, on a faintly mottled ground."""

    y, x = np.mgrid[0:size, 0:size]
    image = colored(color, 0.02 * periodic_noise(rng, size, 4, 4))
    step = size // 8
    # Every other row of dots is shifted half a step.
    shifted_x = (x + (y // step % 2) * step // 2) % step - step / 2
    centered_y = y % step - step / 2
    image[shifted_x**2 + centered_y**2 < (step / 6) ** 2] = dot

    return image


def grass(rng: np.random.Generator, size: int = 512) -> np.ndarray:
    """Grass seen from above: patchy greens with fine speckle."""

    shade = 0.15 * periodic_noise(rng, size, 30, 30) + 0.1 * periodic_noise(rng, size, 1, 1)

    return colored((0.32, 0.45, 0.22), shade)


def grain(rng: np.random.Generator, color: tuple[float, float, float], size: int = 512) -> np.ndarray:
    """Wood grain running along x, for furniture."""

    shade = 0.12 * periodic_noise(rng, size, 50, 3) + 0.04 * periodic_noise(rng, size, 4, 1)

    return colored(color, shade)


def save_png(path: Path, image: np.ndarray) -> None:
    """Save an RGB image with values from 0 to 1 as an 8-bit PNG file."""

    pixels = (image * 255).round().astype(np.uint8)
    height, width, _ = pixels.shape
    rows = b"".join(b"\x00" + pixels[row].tobytes() for row in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    main()
