"""
Generate a proper Video Converter app icon as .icns
Uses only stdlib — no Pillow needed.
Design: dark rounded square, gradient violet background, white play triangle.
"""
import struct, zlib, os, math

def make_png(size):
    w = h = size
    data = bytearray()

    # Rounded square radius
    r = size * 0.22

    for y in range(h):
        data.append(0)  # filter byte
        for x in range(w):
            # Normalised coords centred
            nx = x - w/2
            ny = y - h/2

            # Rounded rect SDF (signed distance)
            qx = abs(nx) - (w/2 - r)
            qy = abs(ny) - (h/2 - r)
            dist = math.sqrt(max(qx,0)**2 + max(qy,0)**2) + min(max(qx,qy),0) - r

            in_bg = dist < 0

            # Gradient: top-left violet → bottom-right deep purple
            t = (x + y) / (w + h)
            bg_r = int(80  + t * (40))
            bg_g = int(60  + t * (20))
            bg_b = int(220 + t * (35))

            # Glow ring inside edge
            ring = dist > -size*0.012 and dist < 0
            if ring:
                glow = max(0, 1 + dist / (size*0.012))
                bg_r = int(bg_r + glow * 80)
                bg_g = int(bg_g + glow * 60)
                bg_b = min(255, int(bg_b + glow * 30))

            # Play triangle (pointing right, centred, slightly left offset)
            cx = nx - w * 0.04
            cy = ny
            tri_h  = h * 0.34
            tri_w  = tri_h * 0.87   # equilateral
            # Three edges of the triangle
            e1 = cx - tri_w * 0.6                            # left edge
            e2 = cy - (cx - tri_w*0.6) * (tri_h / tri_w)     # top-left diagonal
            e3 = cy + (cx - tri_w*0.6) * (tri_h / tri_w)     # bottom-left diagonal
            in_tri = (cx >= -tri_w*0.6 and
                      cx <=  tri_w*0.4 and
                      cy <= (cx + tri_w*0.6) * (tri_h / tri_w) and
                      cy >= -(cx + tri_w*0.6) * (tri_h / tri_w))

            # Soft anti-alias for triangle edge
            tri_alpha = 0.0
            if in_tri:
                # distance to nearest triangle edge for AA
                d1 = cx + tri_w*0.6
                d2 = (tri_h / tri_w) * (cx + tri_w*0.6) - cy
                d3 = (tri_h / tri_w) * (cx + tri_w*0.6) + cy
                edge_d = min(d1, d2, d3)
                aa = min(1.0, edge_d / (size * 0.012))
                tri_alpha = aa

            if not in_bg:
                # Outside rounded rect — fully transparent
                data += bytes([0, 0, 0, 0])
            else:
                pr = int(bg_r * (1 - tri_alpha) + 255 * tri_alpha)
                pg = int(bg_g * (1 - tri_alpha) + 255 * tri_alpha)
                pb = int(bg_b * (1 - tri_alpha) + 255 * tri_alpha)
                # full opaque inside shape
                data += bytes([pr, pg, pb, 255])

    # Build PNG bytes
    raw = bytes(data)

    def png_chunk(tag, body):
        crc = zlib.crc32(tag + body) & 0xffffffff
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)

    # Compress scanlines
    compressed = zlib.compress(raw, 9)

    sig   = b"\x89PNG\r\n\x1a\n"
    ihdr  = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png   = (sig
             + png_chunk(b"IHDR", ihdr)
             + png_chunk(b"IDAT", compressed)
             + png_chunk(b"IEND", b""))
    return png


# Write iconset next to this script
iconset = os.path.join(os.path.dirname(os.path.abspath(__file__)), "AppIcon.iconset")
os.makedirs(iconset, exist_ok=True)

sizes = {
    "icon_16x16.png":      16,
    "icon_16x16@2x.png":   32,
    "icon_32x32.png":      32,
    "icon_32x32@2x.png":   64,
    "icon_64x64.png":      64,
    "icon_64x64@2x.png":   128,
    "icon_128x128.png":    128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png":    256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png":    512,
    "icon_512x512@2x.png": 1024,
}

for name, sz in sizes.items():
    png = make_png(sz)
    with open(f"{iconset}/{name}", "wb") as f:
        f.write(png)
    print(f"  {name} ({sz}px)")

print("Iconset done.")
