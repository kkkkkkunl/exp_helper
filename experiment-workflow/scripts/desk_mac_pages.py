"""Draw the shared A4 export blocks with Cocoa into desk_pdf's JPEG page stream."""
import math

import AppKit as A
from Foundation import NSAttributedString
import _common as C

WIDTH, HEIGHT, LEFT, RIGHT, BOTTOM = 1240, 1754, 92, 1148, 1620


def label(text, size=10, bold=False):
    font = A.NSFont.boldSystemFontOfSize_ if bold else A.NSFont.systemFontOfSize_
    return NSAttributedString.alloc().initWithString_attributes_(text, {
        A.NSFontAttributeName: font(size * 2), A.NSForegroundColorAttributeName: A.NSColor.blackColor()})


def height(text, width):
    return math.ceil(text.boundingRectWithSize_options_(
        (width, 100000), A.NSStringDrawingUsesLineFragmentOrigin).size.height)


def compose(job, folder):
    page = 0
    canvas = None

    def finish():
        data = canvas.representationUsingType_properties_(A.NSBitmapImageFileTypeJPEG, {})
        if not data:
            raise C.SkillError('无法生成 A4 页面')
        (folder/f'{page:05d}.jpg').write_bytes(bytes(data))

    def start():
        nonlocal page, canvas
        if canvas is not None:
            finish()
        page += 1
        canvas = A.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
            None, WIDTH, HEIGHT, 8, 4, True, False, A.NSDeviceRGBColorSpace, 0, 0)
        context = A.NSGraphicsContext.graphicsContextWithBitmapImageRep_(canvas)
        A.NSGraphicsContext.setCurrentContext_(context)
        A.NSColor.whiteColor().setFill()
        A.NSRectFill(((0, 0), (WIDTH, HEIGHT)))
        label(job['header']).drawAtPoint_((LEFT, HEIGHT - 72))
        label(job['footer']).drawAtPoint_((LEFT, 65))
        label(str(page)).drawAtPoint_((WIDTH - 145, 65))
        A.NSColor.lightGrayColor().setFill()
        A.NSRectFill(((LEFT, HEIGHT - 85), (RIGHT - LEFT, 1)))
        return 112

    A.NSGraphicsContext.saveGraphicsState()
    try:
        y = start()
        for block in job['blocks']:
            kind = block['kind']
            if kind == 'break':
                y = start()
            elif kind == 'image':
                image = A.NSImage.alloc().initWithContentsOfFile_(str(block['path']))
                if not image or not image.isValid():
                    raise C.SkillError('无法读取导出图片')
                w, h = image.size()
                scale = min(1050 / w, 1460 / h)
                w, h = w * scale, h * scale
                if y + h > BOTTOM:
                    y = start()
                image.drawInRect_((((WIDTH - w) / 2, HEIGHT - y - h), (w, h)))
                y += h + 15
            elif kind == 'table':
                width = (RIGHT - LEFT) / block['cols']
                if width < 58:
                    raise C.SkillError('表格列数过多，无法放入 A4 页面')
                for i, row in enumerate(block['rows']):
                    cells = [label(s, bold=i == 0) for s in row]
                    h = max([40] + [height(s, width - 16) + 18 for s in cells])
                    if h > BOTTOM - 112:
                        raise C.SkillError('单行表格超出 A4 页面')
                    if y + h > BOTTOM:
                        y = start()
                    for j in range(block['cols']):
                        x = LEFT + j * width
                        A.NSColor.lightGrayColor().setStroke()
                        A.NSBezierPath.strokeRect_(((x, HEIGHT - y - h), (width, h)))
                        if j < len(cells):
                            cells[j].drawInRect_(((x + 8, HEIGHT - y - h + 8), (width - 16, h - 16)))
                    y += h
                y += 15
            else:
                text = block['text']
                while text:
                    if y > BOTTOM - 70:
                        y = start()
                    lo, hi = 0, min(len(text), 10000)
                    while lo < hi:
                        n = (lo + hi + 1) // 2
                        if height(label(text[:n], block['size'], block['bold']), RIGHT - LEFT) <= BOTTOM - y:
                            lo = n
                        else:
                            hi = n - 1
                    if not lo:
                        raise C.SkillError('段落无法放入 A4 页面')
                    line = label(text[:lo], block['size'], block['bold'])
                    h = height(line, RIGHT - LEFT)
                    line.drawInRect_(((LEFT, HEIGHT - y - h), (RIGHT - LEFT, h)))
                    y += h + 8
                    text = text[lo:]
        finish()
    finally:
        A.NSGraphicsContext.restoreGraphicsState()
