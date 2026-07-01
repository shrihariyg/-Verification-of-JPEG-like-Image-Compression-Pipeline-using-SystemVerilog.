"""
diagnose.py — Full end-to-end JPEG RTL validation pipeline.

Workflow:
1. Load RVCE.png, crop to block-aligned size
2. Run SW model (DCT + Quantize + Huffman encode) to get reference bitstream
3. Load RTL bitstream from data/output_bits.hex
4. Compare SW vs RTL byte-by-byte; report first divergence
5. Build JPEG from RTL bitstream and decode it
6. Compute PSNR vs original

Usage:
    python scripts/diagnose.py
"""
import sys
import struct
import numpy as np
from PIL import Image, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True

# ─────────────────────────────────────────────────────────────────────────────
# Standard Luminance Huffman Tables (must match jpeg_huffman_pkg.sv)
# ─────────────────────────────────────────────────────────────────────────────
DC_LUM_BITS = [0,1,5,1,1,1,1,1,1,0,0,0,0,0,0,0]
DC_LUM_VALS = [0,1,2,3,4,5,6,7,8,9,10,11]

AC_LUM_BITS = [0,2,1,3,3,2,4,3,5,5,4,4,0,0,1,0x7d]
AC_LUM_VALS = [
    0x01,0x02,0x03,0x00,0x04,0x11,0x05,0x12,
    0x21,0x31,0x41,0x06,0x13,0x51,0x61,0x07,
    0x22,0x71,0x14,0x32,0x81,0x91,0xa1,0x08,
    0x23,0x42,0xb1,0xc1,0x15,0x52,0xd1,0xf0,
    0x24,0x33,0x62,0x72,0x82,0x09,0x0a,0x16,
    0x17,0x18,0x19,0x1a,0x25,0x26,0x27,0x28,
    0x29,0x2a,0x34,0x35,0x36,0x37,0x38,0x39,
    0x3a,0x43,0x44,0x45,0x46,0x47,0x48,0x49,
    0x4a,0x53,0x54,0x55,0x56,0x57,0x58,0x59,
    0x5a,0x63,0x64,0x65,0x66,0x67,0x68,0x69,
    0x6a,0x73,0x74,0x75,0x76,0x77,0x78,0x79,
    0x7a,0x83,0x84,0x85,0x86,0x87,0x88,0x89,
    0x8a,0x92,0x93,0x94,0x95,0x96,0x97,0x98,
    0x99,0x9a,0xa2,0xa3,0xa4,0xa5,0xa6,0xa7,
    0xa8,0xa9,0xaa,0xb2,0xb3,0xb4,0xb5,0xb6,
    0xb7,0xb8,0xb9,0xba,0xc2,0xc3,0xc4,0xc5,
    0xc6,0xc7,0xc8,0xc9,0xca,0xd2,0xd3,0xd4,
    0xd5,0xd6,0xd7,0xd8,0xd9,0xda,0xe1,0xe2,
    0xe3,0xe4,0xe5,0xe6,0xe7,0xe8,0xe9,0xea,
    0xf1,0xf2,0xf3,0xf4,0xf5,0xf6,0xf7,0xf8,
    0xf9,0xfa
]

# Standard luminance quantization table (row-major, matching jpeg_pkg.sv)
Q = np.array([
    16, 11, 10, 16,  24,  40,  51,  61,
    12, 12, 14, 19,  26,  58,  60,  55,
    14, 13, 16, 24,  40,  57,  69,  56,
    14, 17, 22, 29,  51,  87,  80,  62,
    18, 22, 37, 56,  68, 109, 103,  77,
    24, 35, 55, 64,  81, 104, 113,  92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103,  99,
], dtype=np.int32).reshape(8, 8)

# DCT coefficient ROM (matches dct_1d_real.sv, scaled by 256)
DCT_COEFF = np.array([
     91,  91,  91,  91,  91,  91,  91,  91,
    126, 106,  71,  25, -25, -71,-106,-126,
    118,  49, -49,-118,-118, -49,  49, 118,
    106, -25,-126, -71,  71, 126,  25,-106,
     91, -91, -91,  91,  91, -91, -91,  91,
     71,-126,  25, 106,-106, -25, 126, -71,
     49,-118, 118, -49, -49, 118,-118,  49,
     25, -71, 106,-126, 126,-106,  71, -25,
], dtype=np.int32).reshape(8, 8)

# Zig-Zag scan order (matches zigzag_reorder.sv and jpeg spec)
ZIGZAG_INDEX = [
    0,  1,  8, 16,  9,  2,  3, 10,
   17, 24, 32, 25, 18, 11,  4,  5,
   12, 19, 26, 33, 40, 48, 41, 34,
   27, 20, 13,  6,  7, 14, 21, 28,
   35, 42, 49, 56, 57, 50, 43, 36,
   29, 22, 15, 23, 30, 37, 44, 51,
   58, 59, 52, 45, 38, 31, 39, 46,
   53, 60, 61, 54, 47, 55, 62, 63,
]

# ─────────────────────────────────────────────────────────────────────────────
# Build Huffman encode/decode tables
# ─────────────────────────────────────────────────────────────────────────────
def build_encode_table(bits, vals):
    """Returns dict: symbol -> (code, length)"""
    table = {}
    code = 0
    vi = 0
    for length in range(1, 17):
        for _ in range(bits[length - 1]):
            table[vals[vi]] = (code, length)
            vi += 1
            code += 1
        code <<= 1
    return table

DC_TABLE = build_encode_table(DC_LUM_BITS, DC_LUM_VALS)
AC_TABLE = build_encode_table(AC_LUM_BITS, AC_LUM_VALS)

# ─────────────────────────────────────────────────────────────────────────────
# SW Model: matches the RTL pipeline exactly
# ─────────────────────────────────────────────────────────────────────────────
def hw_dct_1d(row):
    """1D DCT matching dct_1d_real.sv: multiply by scaled coefficients, >> 8 with round."""
    out = np.zeros(8, dtype=np.int32)
    for k in range(8):
        acc = sum(int(row[n]) * int(DCT_COEFF[k, n]) for n in range(8))
        out[k] = (acc + 128) >> 8
    return out

def hw_dct_2d(block):
    """2D DCT matching dct_2d_real.sv: level shift, row DCT, transpose, column DCT."""
    b = block.astype(np.int32) - 128   # Level shift (matches dct_2d_real level_shifted)
    row_dct = np.array([hw_dct_1d(b[i]) for i in range(8)])
    col_dct = np.array([hw_dct_1d(row_dct.T[i]) for i in range(8)])
    return col_dct.T

def hw_quantize(dct_block):
    """Quantization matching the RTL quantizer.sv (round-half-up)."""
    quant = np.zeros((8, 8), dtype=np.int32)
    for i in range(8):
        for j in range(8):
            v = int(dct_block[i, j])
            q = int(Q[i, j])
            R = 65536 // q
            prod = v * R
            rounded = prod + 32768
            quant[i, j] = rounded >> 16
    return quant

def hw_quantize_old(dct_block):
    """Original quantizer formula (always +32768). Matches pre-fix RTL."""
    quant = np.zeros((8, 8), dtype=np.int32)
    for i in range(8):
        for j in range(8):
            v = int(dct_block[i, j])
            q = int(Q[i, j])
            R = 65536 // q
            prod = v * R
            rounded = prod + 32768
            quant[i, j] = rounded >> 16
    return quant

def get_category(val):
    a = abs(val)
    if a == 0:
        return 0
    cat = 0
    while a > 0:
        a >>= 1
        cat += 1
    return cat

def get_amplitude(val, cat):
    if val >= 0:
        return val & ((1 << cat) - 1)
    return (val - 1) & ((1 << cat) - 1)

def encode_block(quant_block, prev_dc):
    """Encode one quantized 8x8 block to (bits_list, new_dc)."""
    flat = quant_block.flatten()
    zz = [flat[ZIGZAG_INDEX[i]] for i in range(64)]

    bits = []

    # DC coefficient (differential)
    diff = int(zz[0]) - prev_dc
    cat = get_category(diff)
    dc_code, dc_len = DC_TABLE[cat]
    bits.append((dc_code, dc_len))
    if cat > 0:
        bits.append((get_amplitude(diff, cat), cat))

    # AC coefficients
    zero_run = 0
    for i in range(1, 64):
        coeff = int(zz[i])
        if coeff == 0:
            zero_run += 1
        else:
            while zero_run >= 16:
                ac_code, ac_len = AC_TABLE[0xF0]
                bits.append((ac_code, ac_len))
                zero_run -= 16
            cat = get_category(coeff)
            sym = (zero_run << 4) | cat
            ac_code, ac_len = AC_TABLE[sym]
            bits.append((ac_code, ac_len))
            bits.append((get_amplitude(coeff, cat), cat))
            zero_run = 0

    # EOB (only if there are trailing zeros)
    if zero_run > 0:
        eob_code, eob_len = AC_TABLE[0x00]
        bits.append((eob_code, eob_len))
    return bits, int(zz[0])

def bits_to_bytes(bit_stream):
    """Pack bit tuples into bytes with JPEG byte stuffing."""
    buf = 0
    count = 0
    result = []
    for code, length in bit_stream:
        if length == 0:
            continue
        buf = (buf << length) | (code & ((1 << length) - 1))
        count += length
        while count >= 8:
            count -= 8
            b = (buf >> count) & 0xFF
            result.append(b)
            if b == 0xFF:
                result.append(0x00)     # Byte stuffing
    # Flush remaining bits (pad with 1s — JPEG standard)
    if count > 0:
        b = ((buf & ((1 << count) - 1)) << (8 - count)) | ((1 << (8 - count)) - 1)
        b &= 0xFF
        result.append(b)
        if b == 0xFF:
            result.append(0x00)         # Byte stuffing even for padding byte
    return bytes(result)

def build_jpeg(bitstream_bytes, width, height, out_path):
    """Wrap bitstream bytes in a valid grayscale JPEG container."""
    # SOI
    data = b'\xFF\xD8'

    # DQT — Luminance table in natural (row-major) order for JPEG file
    data += b'\xFF\xDB\x00\x43\x00'
    data += bytes([
        16, 11, 12, 14, 12, 10, 16, 14,
        13, 14, 18, 17, 16, 19, 24, 40,
        26, 24, 22, 22, 24, 49, 35, 37,
        29, 40, 58, 51, 61, 60, 57, 51,
        56, 55, 64, 72, 92, 78, 64, 68,
        87, 69, 55, 56, 80, 109, 81, 87,
        95, 98, 103, 104, 103, 62, 77, 113,
        121, 112, 100, 120, 92, 101, 103, 99
    ])

    # SOF0 — Baseline DCT
    data += b'\xFF\xC0\x00\x0B\x08'
    data += struct.pack('>HH', height, width)
    data += b'\x01\x01\x11\x00'     # 1 component (Y), 1x1 sampling, Q-table 0

    # DHT — Luminance DC
    data += b'\xFF\xC4\x00\x1F\x00'
    data += b'\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00'
    data += bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])

    # DHT — Luminance AC
    data += b'\xFF\xC4\x00\xB5\x10'
    data += b'\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04\x04\x00\x00\x01\x7D'
    data += bytes(AC_LUM_VALS)

    # SOS — Start of Scan
    data += b'\xFF\xDA\x00\x08\x01\x01\x00\x00\x3F\x00'

    data += bitstream_bytes

    # EOI
    data += b'\xFF\xD9'

    with open(out_path, 'wb') as f:
        f.write(data)
    print(f"  JPEG written: {out_path} ({len(data)} bytes)")

# ─────────────────────────────────────────────────────────────────────────────
# Main diagnostic
# ─────────────────────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print(" JPEG RTL Compression — End-to-End Diagnostic")
    print("=" * 60)

    # ── Step 1: Load image ──────────────────────────────────────────────────
    img_path = 'data/RVCE.png'
    img = Image.open(img_path).convert('L')
    orig_w, orig_h = img.size
    crop_w = (orig_w // 8) * 8
    crop_h = (orig_h // 8) * 8
    img = img.crop((0, 0, crop_w, crop_h))
    pixels = np.array(img)
    H, W = pixels.shape
    print(f"\n[1] Image: {orig_w}x{orig_h} → cropped to {W}x{H} ({(H//8)*(W//8)} blocks)")

    # ── Step 2: Check RTL hex bitstream ────────────────────────────────────
    rtl_hex_path = 'data/output_bits.hex'
    with open(rtl_hex_path) as f:
        rtl_lines = [l.strip() for l in f if l.strip() and l.strip() != 'xx']
    rtl_bytes = bytes([int(l, 16) for l in rtl_lines])
    print(f"\n[2] RTL bitstream: {len(rtl_bytes)} bytes from {rtl_hex_path}")

    # Check for lone 0xFF (not stuffed) — corrupts JPEG decoder
    lone_ff = [i for i in range(len(rtl_bytes) - 1)
               if rtl_bytes[i] == 0xFF and rtl_bytes[i+1] != 0x00]
    # Also check last byte
    if rtl_bytes and rtl_bytes[-1] == 0xFF:
        lone_ff.append(len(rtl_bytes) - 1)
    if lone_ff:
        print(f"  ⚠  WARNING: {len(lone_ff)} unstuffed 0xFF byte(s) found!")
        print(f"     First positions: {lone_ff[:5]}")
        print("     → This will cause JPEG decoders to misinterpret the stream.")
    else:
        print("  ✓  Byte stuffing OK (all 0xFF properly followed by 0x00)")

    # ── Step 3: Generate SW reference bitstream ─────────────────────────────
    print(f"\n[3] Generating SW reference bitstream...")
    all_bits = []
    prev_dc = 0
    for by in range(0, H, 8):
        for bx in range(0, W, 8):
            block = pixels[by:by+8, bx:bx+8]
            dct   = hw_dct_2d(block)
            quant = hw_quantize(dct)
            block_bits, dc_val = encode_block(quant, prev_dc)
            all_bits.extend(block_bits)
            prev_dc = dc_val
    sw_bytes = bits_to_bytes(all_bits)
    print(f"  SW bitstream: {len(sw_bytes)} bytes")

    # ── Step 4: Compare SW vs RTL ───────────────────────────────────────────
    print(f"\n[4] Comparing SW vs RTL bitstreams...")
    print(f"  SW  first 16: {' '.join(f'{b:02x}' for b in sw_bytes[:16])}")
    print(f"  RTL first 16: {' '.join(f'{b:02x}' for b in rtl_bytes[:16])}")

    mismatch_pos = None
    for i, (s, r) in enumerate(zip(sw_bytes, rtl_bytes)):
        if s != r:
            mismatch_pos = i
            break

    if mismatch_pos is None:
        if len(sw_bytes) == len(rtl_bytes):
            print("  ✓  Bitstreams MATCH perfectly!")
        else:
            print(f"  ⚠  Lengths differ: SW={len(sw_bytes)}, RTL={len(rtl_bytes)}")
            print("     Content matches up to the shorter length.")
    else:
        ctx_start = max(0, mismatch_pos - 4)
        print(f"  ✗  First mismatch at byte {mismatch_pos}:")
        print(f"     SW : {' '.join(f'{b:02x}' for b in sw_bytes[ctx_start:mismatch_pos+8])}")
        print(f"     RTL: {' '.join(f'{b:02x}' for b in rtl_bytes[ctx_start:mismatch_pos+8])}")

    # ── Step 5: Build JPEG from RTL bitstream ───────────────────────────────
    print(f"\n[5] Building JPEG from RTL bitstream...")
    rtl_jpg_path = 'data/final_image.jpg'
    build_jpeg(rtl_bytes, W, H, rtl_jpg_path)

    # Also build from SW reference for comparison
    sw_jpg_path = 'data/sw_model_recon.jpg'
    build_jpeg(sw_bytes, W, H, sw_jpg_path)

    # ── Step 6: Decode JPEG and compute PSNR ───────────────────────────────
    print(f"\n[6] Decoding JPEG and computing PSNR...")
    try:
        rtl_dec = np.array(Image.open(rtl_jpg_path).convert('L'))
        sw_dec  = np.array(Image.open(sw_jpg_path).convert('L'))
        orig_arr = pixels

        h_cmp = min(orig_arr.shape[0], rtl_dec.shape[0])
        w_cmp = min(orig_arr.shape[1], rtl_dec.shape[1])
        orig_arr = orig_arr[:h_cmp, :w_cmp]
        rtl_dec  = rtl_dec[:h_cmp, :w_cmp]

        mse_rtl = np.mean((orig_arr.astype(float) - rtl_dec.astype(float)) ** 2)
        psnr_rtl = 20 * np.log10(255.0 / np.sqrt(mse_rtl)) if mse_rtl > 0 else float('inf')
        avg_err_rtl = np.mean(np.abs(orig_arr.astype(float) - rtl_dec.astype(float)))

        h_cmp2 = min(orig_arr.shape[0], sw_dec.shape[0])
        w_cmp2 = min(orig_arr.shape[1], sw_dec.shape[1])
        sw_dec2 = sw_dec[:h_cmp2, :w_cmp2]
        orig2 = orig_arr[:h_cmp2, :w_cmp2]

        mse_sw = np.mean((orig2.astype(float) - sw_dec2.astype(float)) ** 2)
        psnr_sw = 20 * np.log10(255.0 / np.sqrt(mse_sw)) if mse_sw > 0 else float('inf')

        print(f"  RTL PSNR: {psnr_rtl:.2f} dB  (avg pixel error: {avg_err_rtl:.2f})")
        print(f"  SW  PSNR: {psnr_sw:.2f} dB  (reference)")

        # Save decoded RTL image as PNG for visual inspection
        Image.fromarray(rtl_dec).save('data/uncompressed_result.png')
        print(f"  Saved decoded image: data/uncompressed_result.png")

        if psnr_rtl > 30:
            print(f"\n  ✓  RTL PSNR > 30 dB — PASS!")
        elif psnr_rtl > 20:
            print(f"\n  ⚠  RTL PSNR {psnr_rtl:.1f} dB — acceptable but not great")
        else:
            print(f"\n  ✗  RTL PSNR {psnr_rtl:.1f} dB — poor quality, pipeline bug likely")

        print(f"\n  Original Block[0,0]:")
        print(pixels[:8, :8])
        print(f"\n  RTL Decoded Block[0,0]:")
        print(rtl_dec[:8, :8])

    except Exception as e:
        print(f"  ✗  Failed to decode JPEG: {e}")
        print("     The RTL bitstream likely has a structural error.")
        print("     Check for lone 0xFF bytes or malformed Huffman codes.")

    print("\n" + "=" * 60)
    print(" Diagnostic complete.")
    print("=" * 60)

if __name__ == '__main__':
    main()
