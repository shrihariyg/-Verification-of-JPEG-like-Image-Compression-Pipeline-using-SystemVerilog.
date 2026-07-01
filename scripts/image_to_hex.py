import sys
from PIL import Image

def image_to_hex(img_path, hex_path):
    try:
        # Open image and convert to grayscale
        img = Image.open(img_path).convert('L')
        width, height = img.size
        
        # Crop to multiples of 8 (since JPEG works on 8x8 blocks)
        new_width = (width // 8) * 8
        new_height = (height // 8) * 8
        if new_width != width or new_height != height:
            print(f"Warning: Cropping image from {width}x{height} to {new_width}x{new_height}")
            img = img.crop((0, 0, new_width, new_height))
            width, height = new_width, new_height

        pixels = img.load()
        
        with open(hex_path, 'w') as f:
            for by in range(0, height, 8):
                for bx in range(0, width, 8):
                    for y in range(8):
                        for x in range(8):
                            p = pixels[bx + x, by + y]
                            f.write(f"{p:02x}\n")
        
        print(f"Successfully converted {img_path} ({width}x{height}) to {hex_path}")
        print(f"Use this command in hex_to_jpg.py later: python hex_to_jpg.py output_bits.hex final_image.jpg {width} {height}")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python image_to_hex.py <input_image> <output_hex>")
    else:
        image_to_hex(sys.argv[1], sys.argv[2])
