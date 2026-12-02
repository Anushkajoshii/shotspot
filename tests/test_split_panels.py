from PIL import Image, ImageDraw

from ml.views import split_panels


def stacked(heights, w=400):
    img = Image.new("RGB", (w, sum(heights)))
    d, y = ImageDraw.Draw(img), 0
    for i, h in enumerate(heights):
        d.rectangle((0, y, w, y + h - 1), fill=(30 + 70 * (i % 3), 120 if i % 2 else 20, 90))
        y += h
    return img


def test_finds_every_frame_of_a_stacked_collage():
    panels = split_panels(stacked([150, 150, 150, 150, 140]))
    assert [p.size for p in panels] == [(400, 150)] * 4 + [(400, 140)]


def test_leaves_ordinary_photos_alone():
    assert split_panels(Image.new("RGB", (640, 480), (90, 90, 90))) == []  # landscape
    assert split_panels(stacked([300, 300])) == []  # two halves isn't a collage
    assert split_panels(stacked([100, 300, 600])) == []  # uneven bands: a scene, not frames
    assert split_panels(stacked([60, 60, 60], w=100)) == []  # too small to tell
