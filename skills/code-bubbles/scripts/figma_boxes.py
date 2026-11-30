"""
Figma boxes: the box of every layer in a Figma get_metadata dump, in the pixels of a picture of its root layer.

get_metadata gives each layer's x and y relative to its parent frame, not to the picture. A box needs every ancestor's
offset added up, and doing that by hand is how a banner's boxes ended up 16px off: the text was measured from the
icon beside it instead of from its own frame.

    python3 figma_boxes.py metadata.xml             # every layer: id, [x, y, w, h], name
    python3 figma_boxes.py metadata.xml Title       # only layers whose name contains "Title"

Save the XML get_metadata returns for the node you screenshot (a component variant, a frame) to metadata.xml first.
The root's own x and y are dropped, so its top-left is 0, 0, the same as the screenshot's. If the screenshot has a
margin (a drop shadow adds one, even with contentsOnly), trim it to the root's width and height before using the boxes.
"""
import re
import sys
import xml.etree.ElementTree as ET


def boxes(xml_text):
    """[(id, [x, y, w, h], name, hidden)] for every layer under the root, in document order."""
    xml_text = re.sub(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", xml_text)
    root = ET.fromstring(xml_text[xml_text.index("<"):xml_text.rindex(">") + 1])
    out = []

    def walk(node, ox, oy, hidden):
        for child in node:
            x, y = ox + float(child.get("x", 0)), oy + float(child.get("y", 0))
            w, h = float(child.get("width", 0)), float(child.get("height", 0))
            hid = hidden or child.get("hidden") == "true"
            out.append((child.get("id"), [round(x, 2), round(y, 2), round(w, 2), round(h, 2)], child.get("name", ""), hid))
            walk(child, x, y, hid)

    walk(root, 0.0, 0.0, False)
    return out


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        rows = boxes(f.read())
    want = sys.argv[2].lower() if len(sys.argv) > 2 else None
    for id_, box, name, hidden in rows:
        if want is None or want in name.lower():
            print(f"{id_:>16}  {str(box):30} {name[:70]}{'  (hidden)' if hidden else ''}")
