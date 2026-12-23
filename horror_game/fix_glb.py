import json
import struct

def make_glb_contiguous(src_path, dst_path):
    with open(src_path, "rb") as f:
        data = f.read()

    magic, version, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "Not a valid GLB file"

    offset = 12
    json_bytes = None
    bin_bytes = bytearray()

    while offset < length:
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk_data = data[offset:offset + chunk_len]
        offset += chunk_len

        if chunk_type == 0x4E4F534A:  # JSON
            json_bytes = chunk_data
        elif chunk_type == 0x004E4942:  # BIN
            bin_bytes.extend(bytearray(chunk_data))

    assert json_bytes is not None, "Missing JSON chunk"
    gltf_json = json.loads(json_bytes.decode("utf-8").rstrip(" \t\r\n\x00"))

    # Pad BIN to 4-byte alignment
    while len(bin_bytes) % 4 != 0:
        bin_bytes.append(0)

    new_json = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
    while len(new_json) % 4 != 0:
        new_json += b" "

    total_len = 12 + 8 + len(new_json) + (8 + len(bin_bytes) if bin_bytes else 0)

    with open(dst_path, "wb") as out:
        out.write(struct.pack("<III", 0x46546C67, 2, total_len))
        out.write(struct.pack("<II", len(new_json), 0x4E4F534A))
        out.write(new_json)
        if bin_bytes:
            out.write(struct.pack("<II", len(bin_bytes), 0x004E4942))
            out.write(bytes(bin_bytes))

    anims = gltf_json.get("animations", [])
    skins = gltf_json.get("skins", [])
    print(f"Saved: {dst_path} | Animations: {len(anims)} | Skins/Bones: {len(skins)}")

make_glb_contiguous(
    "assets/pennywise_animated_low_poly.glb",
    "assets/pennywise_fixed.glb",
)