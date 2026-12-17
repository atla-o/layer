# Layer

This is the Layer developed on asahi: the media-files Layer, renamed Layer.

It is the PySide6 / QML app in `gfl.py` and `qml/Main.qml`. The window title and the top-left label are Layer. The left rail is Games, Films, Audio, Linux, and Logic. Logic holds the Reasoning UI. Emulator launchers sit at the bottom of the Linux page. Covers live in `covers/`.

Wheel scrolling is the faster handler already in `qml/Main.qml`: trackpad `pixelDelta` times 6.5, and a mouse notch times 110 times 7.5. Leave that speed in place.

The older office overlay in the repository root is the previous gamified Layer. It is kept here so that work is not deleted, but it is not the Layer being developed on asahi. Further Layer changes go in this folder.
