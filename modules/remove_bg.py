from flask import Blueprint, render_template, request, jsonify, send_file
import os
import tempfile
from datetime import datetime
from io import BytesIO
import base64
from PIL import Image, ImageDraw
import requests
import io
import json
import logging
import numpy as np

# Create blueprint
remove_bg_bp = Blueprint('remove_bg', __name__, 
                        template_folder='templates',
                        static_folder='static',
                        url_prefix='/bg-remover')

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_remove_bg(app):
    app.register_blueprint(remove_bg_bp)

@remove_bg_bp.route('/')
def index():
    return render_template('modules/remove_bg.html')

def remove_bg_with_rembg(image_data):
    """Remove background using rembg library"""
    try:
        from rembg import remove
        from PIL import Image
        
        # Convert bytes to PIL Image
        input_image = Image.open(io.BytesIO(image_data))
        
        # Remove background
        output_image = remove(input_image)
        
        logger.info("Rembg: Background removed successfully")
        return output_image
        
    except ImportError as e:
        logger.error(f"Rembg import error: {str(e)}")
        return None
    except Exception as e:
        logger.error(f"Rembg processing error: {str(e)}")
        return None

def remove_bg_advanced(image_data):
    """Advanced background removal with better edge detection"""
    try:
        input_image = Image.open(io.BytesIO(image_data))
        
        # Convert to RGBA
        if input_image.mode != 'RGBA':
            input_image = input_image.convert('RGBA')
        
        # Convert to numpy array for processing
        img_array = np.array(input_image)
        
        # Create alpha channel based on color similarity
        height, width, _ = img_array.shape
        
        # Detect background by checking edges (common background is at edges)
        edge_samples = []
        
        # Sample edges to detect background color
        for y in [0, height-1]:  # Top and bottom edges
            for x in range(width):
                edge_samples.append(img_array[y, x][:3])
        for x in [0, width-1]:   # Left and right edges
            for y in range(height):
                edge_samples.append(img_array[y, x][:3])
        
        # Find most common background color
        if edge_samples:
            # Simple approach: use average of edge colors as background
            bg_color = np.mean(edge_samples, axis=0)
        else:
            bg_color = np.array([255, 255, 255])  # Default to white
        
        # Create alpha channel
        alpha = np.ones((height, width), dtype=np.uint8) * 255
        
        for y in range(height):
            for x in range(width):
                pixel = img_array[y, x][:3]
                # Calculate color distance from background
                color_distance = np.sqrt(np.sum((pixel - bg_color) ** 2))
                
                # If color is similar to background, make transparent
                if color_distance < 100:  # Adjust threshold as needed
                    alpha[y, x] = 0
                # Also remove very light colors
                elif np.mean(pixel) > 240:
                    alpha[y, x] = 0
        
        # Apply alpha channel
        img_array[:, :, 3] = alpha
        
        # Convert back to PIL Image
        result_image = Image.fromarray(img_array, 'RGBA')
        logger.info("Advanced removal: Background processing completed")
        return result_image
        
    except Exception as e:
        logger.error(f"Advanced removal error: {str(e)}")
        return None

def remove_bg_simple(image_data):
    """Simple but effective background removal"""
    try:
        input_image = Image.open(io.BytesIO(image_data))
        
        # Convert to RGBA
        if input_image.mode != 'RGBA':
            input_image = input_image.convert('RGBA')
        
        width, height = input_image.size
        pixels = input_image.load()
        
        # Create new transparent image
        output_image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        new_pixels = output_image.load()
        
        # Sample background from corners
        corner_colors = [
            pixels[0, 0][:3],           # Top-left
            pixels[width-1, 0][:3],     # Top-right  
            pixels[0, height-1][:3],    # Bottom-left
            pixels[width-1, height-1][:3]  # Bottom-right
        ]
        
        # Calculate average background color
        avg_bg = [int(sum(c[i] for c in corner_colors) / len(corner_colors)) for i in range(3)]
        
        # Remove background
        for x in range(width):
            for y in range(height):
                r, g, b, a = pixels[x, y]
                
                # Calculate color similarity to background
                similarity = abs(r - avg_bg[0]) + abs(g - avg_bg[1]) + abs(b - avg_bg[2])
                
                # If similar to background, make transparent
                if similarity < 100:  # Adjust this threshold
                    new_pixels[x, y] = (r, g, b, 0)
                else:
                    new_pixels[x, y] = (r, g, b, a)
        
        logger.info("Simple removal: Background processing completed")
        return output_image
        
    except Exception as e:
        logger.error(f"Simple removal error: {str(e)}")
        return None

def apply_color_background(foreground, color_hex):
    """Apply solid color background"""
    try:
        # Remove # from hex
        color_hex = color_hex.lstrip('#')
        
        # Convert to RGB
        if len(color_hex) == 6:
            r = int(color_hex[0:2], 16)
            g = int(color_hex[2:4], 16)
            b = int(color_hex[4:6], 16)
        elif len(color_hex) == 3:
            r = int(color_hex[0]*2, 16)
            g = int(color_hex[1]*2, 16)
            b = int(color_hex[2]*2, 16)
        else:
            r, g, b = 255, 255, 255  # Default white
        
        # Create background
        background = Image.new('RGBA', foreground.size, (r, g, b, 255))
        
        # Composite images
        result = Image.alpha_composite(background, foreground)
        return result
        
    except Exception as e:
        logger.error(f"Color background error: {str(e)}")
        return foreground

def apply_image_background(foreground, bg_image_data):
    """Apply image background"""
    try:
        # Decode background image
        bg_bytes = base64.b64decode(bg_image_data)
        background = Image.open(io.BytesIO(bg_bytes))
        
        # Resize background to match foreground
        background = background.resize(foreground.size, Image.Resampling.LANCZOS)
        
        # Convert to RGBA if needed
        if background.mode != 'RGBA':
            background = background.convert('RGBA')
        
        # Composite images
        result = Image.alpha_composite(background, foreground)
        return result
        
    except Exception as e:
        logger.error(f"Image background error: {str(e)}")
        return foreground

@remove_bg_bp.route('/remove-background', methods=['POST'])
def remove_background():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check file type
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid image. Supported formats: {", ".join(allowed_extensions)}'
            })
        
        # Read image file
        image_data = file.read()
        
        # Get background options
        bg_options_json = request.form.get('bg_options', '{}')
        bg_options = json.loads(bg_options_json)
        bg_type = bg_options.get('type', 'transparent')
        
        logger.info(f"Processing image with background option: {bg_type}")
        
        # Try different background removal methods in order
        processed_image = None
        
        # Method 1: Rembg (primary - should work now)
        logger.info("Trying Rembg...")
        processed_image = remove_bg_with_rembg(image_data)
        
        # Method 2: Advanced removal
        if not processed_image:
            logger.info("Trying advanced removal...")
            processed_image = remove_bg_advanced(image_data)
        
        # Method 3: Simple removal
        if not processed_image:
            logger.info("Trying simple removal...")
            processed_image = remove_bg_simple(image_data)
        
        # Final fallback
        if not processed_image:
            logger.warning("All removal methods failed")
            return jsonify({
                'success': False,
                'message': 'Background removal failed. Please try another image or check the logs.'
            })
        
        # Apply background if specified
        if bg_type == 'color' and bg_options.get('color'):
            logger.info("Applying color background")
            processed_image = apply_color_background(processed_image, bg_options['color'])
        elif bg_type == 'image' and bg_options.get('bg_image_data'):
            logger.info("Applying image background")
            processed_image = apply_image_background(processed_image, bg_options['bg_image_data'])
        
        # Convert to base64 for response
        img_str = image_to_base64(processed_image)
        
        return jsonify({
            'success': True,
            'image_data': img_str,
            'filename': generate_filename(file.filename),
            'message': 'Background removed successfully using AI!'
        })
        
    except Exception as e:
        logger.error(f"Background removal error: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'Error processing image: {str(e)}'
        })

def image_to_base64(image):
    """Convert PIL Image to base64 string"""
    buffered = BytesIO()
    image.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode()

def generate_filename(original_name):
    """Generate output filename"""
    name_without_ext = os.path.splitext(original_name)[0]
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    return f'{name_without_ext}_no_bg_{timestamp}.png'

@remove_bg_bp.route('/download', methods=['POST'])
def download_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        filename = data.get('filename', 'image_no_bg.png')
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        image_bytes = base64.b64decode(image_data)
        
        return send_file(
            BytesIO(image_bytes),
            as_attachment=True,
            download_name=filename,
            mimetype='image/png'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Download failed: {str(e)}'
        })

@remove_bg_bp.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check file type
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid image. Supported formats: {", ".join(allowed_extensions)}'
            })
        
        # Get file info
        file_data = file.read()
        file_size = len(file_data)
        
        # Check file size
        max_size = 20 * 1024 * 1024
        if file_size > max_size:
            return jsonify({
                'success': False,
                'message': f'File size too large. Maximum size is 20MB.'
            })
        
        # Create preview
        file.seek(0)
        image = Image.open(file.stream)
        width, height = image.size
        
        # Create thumbnail
        image.thumbnail((300, 300))
        buffered = BytesIO()
        image.save(buffered, format="JPEG", quality=85)
        preview_data = base64.b64encode(buffered.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'size': file_size,
            'dimensions': f'{width}x{height}',
            'preview': preview_data,
            'message': 'Image ready for background removal'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing file: {str(e)}'
        })

@remove_bg_bp.route('/upload-bg-image', methods=['POST'])
def upload_bg_image():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check file type
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid image.'
            })
        
        # Read and encode image
        image_data = file.read()
        
        # Create preview
        image = Image.open(io.BytesIO(image_data))
        image.thumbnail((300, 300))
        buffered = BytesIO()
        image.save(buffered, format="JPEG", quality=85)
        preview_data = base64.b64encode(buffered.getvalue()).decode()
        
        # Store full image data
        full_image_data = base64.b64encode(image_data).decode('utf-8')
        
        return jsonify({
            'success': True,
            'image_data': preview_data,
            'full_image_data': full_image_data,
            'filename': file.filename,
            'message': 'Background image uploaded successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing background image: {str(e)}'
        })

# # Test function to check if rembg is working
# def test_rembg():
#     """Test if rembg is working properly"""
#     try:
#         from rembg import remove
#         # Create a simple test image
#         test_image = Image.new('RGB', (100, 100), color='red')
#         test_image = remove(test_image)
#         logger.info("✅ Rembg test: SUCCESS")
#         return True
#     except Exception as e:
#         logger.error(f"❌ Rembg test failed: {str(e)}")
#         return False

# # Test on import
# logger.info("Initializing background remover...")
# test_rembg()