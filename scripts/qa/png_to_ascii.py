#!/usr/bin/env python3
"""Convert PNG image to ASCII art for terminal display."""

import sys
from pathlib import Path

try:
    from PIL import Image
    import numpy as np
except ImportError:
    print("PIL (Pillow) not available. Install with: pip install Pillow")
    sys.exit(1)


def image_to_ascii(image_path: Path, width: int = 40, height: int = 20) -> str:
    """Convert image to ASCII art."""
    # ASCII characters from darkest to lightest
    ascii_chars = "@%#*+=-:. "
    
    try:
        # Open and convert image
        img = Image.open(image_path)
        
        # Convert to grayscale
        img = img.convert('L')
        
        # Resize image
        img = img.resize((width, height))
        
        # Convert to numpy array
        pixels = np.array(img)
        
        # Normalize pixel values to ASCII character range
        pixels = pixels / 255.0
        
        # Convert to ASCII
        ascii_art = ""
        for row in pixels:
            for pixel in row:
                ascii_art += ascii_chars[int(pixel * (len(ascii_chars) - 1))]
            ascii_art += "\n"
        
        return ascii_art
    
    except Exception as e:
        return f"Error converting image: {e}"


def create_miri_logo_ascii() -> str:
    """Create a stylized MIRI logo in ASCII."""
    # Based on the MIRI logo design (circular with geometric elements)
    logo = """
    ╭─────────────╮
    │   ░░░░░░░   │
    │ ░░░░░░░░░░░ │
    │░░░░░░░░░░░░░│
    │░░░░ ███ ░░░░│
    │░░░ ░███░ ░░░│
    │░░░░ ███ ░░░░│
    │░░░░░░░░░░░░░│
    │ ░░░░░░░░░░░ │
    │   ░░░░░░░   │
    ╰─────────────╯
    """
    return logo


if __name__ == "__main__":
    image_path = Path("assets/img/miri-green.png")
    
    if image_path.exists():
        print("Converting MIRI logo to ASCII...")
        ascii_art = image_to_ascii(image_path, width=30, height=15)
        print("ASCII Art:")
        print(ascii_art)
    else:
        print(f"Image not found: {image_path}")
        print("Using stylized ASCII logo:")
        print(create_miri_logo_ascii())
