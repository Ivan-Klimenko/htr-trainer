"""Page pictures compared by look (spec training-set: no near copy of a kept-out page trains): a difference hash of
the page, and the number of differing bits."""
import io

from PIL import Image

NEAR_COPY_BITS = 6       # a named value (pages differing in at most this many of 64 bits are near copies)


def dhash(png):
    """64 bits: whether each pixel of a 9 x 8 grey thumbnail is brighter than its right neighbour."""
    with Image.open(io.BytesIO(png)) as image:
        small = image.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    pixels = list(small.tobytes())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return bits


def distance(a, b):
    return bin(a ^ b).count("1")
