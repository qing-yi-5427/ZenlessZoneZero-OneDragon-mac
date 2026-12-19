"""macOS 运行时 Dock 图标。"""

from pathlib import Path

from AppKit import NSApplication, NSCompositingOperationSourceOver, NSImage, NSZeroRect


def dock_icon(source: NSImage, size: int = 256) -> NSImage:
    """让图案居中占画布的 80%，为 Dock 留出与系统应用相近的边距。"""
    canvas = NSImage.alloc().initWithSize_((size, size))
    edge = round(size * 0.80)
    inset = (size - edge) / 2
    canvas.lockFocus()
    try:
        source.drawInRect_fromRect_operation_fraction_(
            ((inset, inset), (edge, edge)), NSZeroRect, NSCompositingOperationSourceOver, 1.0
        )
    finally:
        canvas.unlockFocus()
    return canvas


def set_dock_icon(path: Path) -> None:
    """仅修改当前进程的 Dock 显示，保留窗口及启动器原图。"""
    source = NSImage.alloc().initWithContentsOfFile_(str(path))
    if source is not None:
        NSApplication.sharedApplication().setApplicationIconImage_(dock_icon(source))
