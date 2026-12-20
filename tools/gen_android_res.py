"""Генератор ресурсов Android из общего набора иконок десктопной оболочки.
Запуск:  python tools/gen_android_res.py
Создаёт vector drawable'ы и PNG-иконки лаунчера в android/app/src/main/res.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP = os.path.join(ROOT, "desktop")
if DESKTOP not in sys.path:
    sys.path.insert(0, DESKTOP)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from astra_app.icons import PATHS, app_icon_pixmap  # noqa: E402

RES = os.path.join(ROOT, "android", "app", "src", "main", "res")

VECTOR_NAMES = [
    "back", "forward", "reload", "close", "plus", "home", "star", "settings",
    "history", "bookmarks", "shield", "gauge", "menu", "tabs", "globe", "logo",
    "image", "trash", "external", "lock", "chevron_down", "search",
]

VECTOR_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#FFFFFFFF"
        android:pathData="{path}" />
</vector>
"""

ADAPTIVE_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
</adaptive-icon>
"""

FOREGROUND_XML = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <group
        android:scaleX="1.9"
        android:scaleY="1.9"
        android:translateX="31.2"
        android:translateY="31.2">
        <path
            android:fillColor="#FFFFFFFF"
            android:pathData="{path}" />
    </group>
</vector>
"""

DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main():
    app = QGuiApplication(sys.argv)

    drawable = os.path.join(RES, "drawable")
    for name in VECTOR_NAMES:
        write(os.path.join(drawable, "ic_%s.xml" % name), VECTOR_TEMPLATE.format(path=PATHS[name]))

    write(os.path.join(drawable, "ic_launcher_foreground.xml"), FOREGROUND_XML.format(path=PATHS["logo"]))
    for res_name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        write(os.path.join(RES, "mipmap-anydpi-v26", res_name), ADAPTIVE_XML)

    for density, size in DENSITIES.items():
        folder = os.path.join(RES, "mipmap-" + density)
        os.makedirs(folder, exist_ok=True)
        pm = app_icon_pixmap(size, "#8B5CF6")
        img = pm.toImage().scaled(size, size)
        img.save(os.path.join(folder, "ic_launcher.png"), "PNG")
        pr = app_icon_pixmap(size, "#8B5CF6", float(size) / 2.0)
        pr.toImage().scaled(size, size).save(os.path.join(folder, "ic_launcher_round.png"), "PNG")
        print("icons", density, size)

    print("Android resources generated in", RES)
    print("count:", len(VECTOR_NAMES) + 3)


if __name__ == "__main__":
    main()
