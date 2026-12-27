import cv2

from vinylverse.cli import main, render_still


def test_still_command_writes_an_image(tmp_path):
    out = tmp_path / "still.png"
    assert main(["still", "-o", str(out), "--scale", "0.25"]) == 0
    img = cv2.imread(str(out))
    assert img is not None and img.shape[0] > img.shape[1]  # portrait frame


def test_scene_only_crops_the_panel():
    full = render_still(scale=0.25)
    scene = render_still(scale=0.25, scene_only=True)
    assert scene.shape[0] < full.shape[0] and scene.shape[1] == full.shape[1]
