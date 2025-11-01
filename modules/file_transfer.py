import os
import uuid
import json
import qrcode
import io
import base64
import time
import threading
import logging
from flask import Blueprint, render_template, request, jsonify, url_for, send_file, current_app, abort
from werkzeug.utils import secure_filename
from threading import Lock

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

file_transfer_bp = Blueprint('file_transfer', __name__, template_folder='templates')

# directory where uploaded files will be stored
UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# in-memory metadata only (not file bytes)
active_transfers = {}
transfer_lock = Lock()

# default maximum allowed file size (can be overridden on app.config)
DEFAULT_MAX_CONTENT_LENGTH = 100 * 1024 * 1024 * 1024  # 100 GB
CHUNK_SIZE_DEFAULT = 5 * 1024 * 1024  # 5 MB
TRANSFER_EXPIRY_SECONDS = 3600  # 1 hour
CLEANUP_INTERVAL_SECONDS = 300  # 5 minutes


@file_transfer_bp.route('/')
def index():
    # Provide a simple page that can be extended. If you have your own template, update path.
    return render_template('modules/file_transfer.html')


@file_transfer_bp.route('/upload', methods=['POST'])
def upload_file():
    """
    Accept a single file upload, save it to disk, create a transfer entry (metadata only),
    and return transfer_id + share URL + QR code (base64 PNG).
    """
    # Respect app config MAX_CONTENT_LENGTH if set, otherwise use default
    max_len = current_app.config.get('MAX_CONTENT_LENGTH', DEFAULT_MAX_CONTENT_LENGTH)
    if 'file' not in request.files:
        return jsonify({'error': 'No file part in request'}), 400

    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    filename = secure_filename(file.filename)
    if filename == '':
        return jsonify({'error': 'Invalid filename'}), 400

    # Create unique transfer id and file path
    transfer_id = str(uuid.uuid4())
    saved_filename = f"{transfer_id}_{filename}"
    file_path = os.path.join(UPLOAD_FOLDER, saved_filename)

    # Save file to disk in chunks to avoid memory issues
    total_bytes = 0
    try:
        with open(file_path, 'wb') as f:
            chunk = file.stream.read(8192)
            while chunk:
                total_bytes += len(chunk)
                # Fixed: Handle max_len=None (unlimited) gracefully
                if max_len is not None and total_bytes > max_len:
                    # Remove partial file
                    try:
                        os.remove(file_path)
                    except Exception:
                        pass
                    logger.warning(f"File {filename} exceeds max size ({max_len} bytes)")
                    return jsonify({'error': 'File exceeds allowed maximum size'}), 413
                f.write(chunk)
                chunk = file.stream.read(8192)
    except Exception as e:
        logger.exception("Failed saving uploaded file")
        # cleanup if partial
        try:
            os.remove(file_path)
        except Exception:
            pass
        return jsonify({'error': 'Failed to save file'}), 500

    logger.info(f"Uploaded file: {filename}, size: {total_bytes} bytes")

    # Prepare and store transfer metadata (no raw bytes)
    chunk_size = CHUNK_SIZE_DEFAULT
    total_chunks = (total_bytes + chunk_size - 1) // chunk_size
    now = time.time()
    with transfer_lock:
        active_transfers[transfer_id] = {
            'filename': filename,
            'saved_filename': saved_filename,
            'file_path': file_path,
            'size': total_bytes,
            'chunk_size': chunk_size,
            'status': 'waiting',
            'progress': 0,
            'downloaded_chunks': 0,
            'total_chunks': total_chunks,
            'created_at': now,
            'start_time': None,
            'last_update_time': None,
            'transferred_bytes': 0
        }

    # Generate share URL using url_for to be robust
    try:
        share_url = url_for('file_transfer.download_file', transfer_id=transfer_id, _external=True)
    except RuntimeError:
        # fallback if url_for fails (rare)
        share_url = f"{request.host_url.rstrip('/')}/tools/file_transfer/download/{transfer_id}"

    # Generate QR Code (base64 PNG)
    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(share_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    qr_img.save(buffer, format='PNG')
    buffer.seek(0)
    qr_code_b64 = base64.b64encode(buffer.getvalue()).decode()

    return jsonify({
        'success': True,
        'transfer_id': transfer_id,
        'share_url': share_url,
        'qr_code': f"data:image/png;base64,{qr_code_b64}",
        'filename': filename,
        'size': total_bytes,
        'total_chunks': total_chunks
    })


@file_transfer_bp.route('/download/<transfer_id>')
def download_file(transfer_id):
    """
    Render the download page/UI that will request chunks using download_chunk endpoint.
    If the transfer doesn't exist, show an error page (or JSON).
    """
    with transfer_lock:
        info = active_transfers.get(transfer_id)

    if not info:
        # Render a simple error template or return JSON
        return render_template('modules/file_transfer.html', error="File not found or expired"), 404

    return render_template('modules/file_transfer.html',
                           download_mode=True,
                           transfer_id=transfer_id,
                           filename=info['filename'],
                           size=info['size'])


@file_transfer_bp.route('/download_chunk/<transfer_id>/<int:chunk_index>')
def download_chunk(transfer_id, chunk_index):
    """
    Return one chunk (base64) for the requested transfer and chunk index.
    """
    with transfer_lock:
        info = active_transfers.get(transfer_id)

    if not info:
        return jsonify({'error': 'Transfer not found'}), 404

    try:
        file_size = info['size']
        chunk_size = info['chunk_size']
        start = int(chunk_index) * chunk_size
        if start >= file_size or chunk_index < 0:
            return jsonify({'error': 'Invalid chunk index'}), 400

        end = min(start + chunk_size, file_size)
        is_last = end >= file_size

        # Read only the needed bytes from disk
        with open(info['file_path'], 'rb') as f:
            f.seek(start)
            chunk_data = f.read(end - start)

        # Update metadata safely
        current_time = time.time()
        with transfer_lock:
            if info['start_time'] is None:
                info['start_time'] = current_time
            info['last_update_time'] = current_time
            info['status'] = 'downloading' if not is_last else 'completed'
            # increment downloaded_chunks if this chunk hasn't been marked yet
            # we store the highest chunk index seen
            info['downloaded_chunks'] = max(info.get('downloaded_chunks', 0), chunk_index + 1)
            # Cumulative transferred bytes
            info['transferred_bytes'] = max(info.get('transferred_bytes', 0), end)
            info['total_chunks'] = (info['size'] + chunk_size - 1) // chunk_size
            info['progress'] = int((info['downloaded_chunks'] / info['total_chunks']) * 100)

            # compute speed
            elapsed = max(1e-6, (current_time - info['start_time']))
            speed = info['transferred_bytes'] / elapsed

        # Return the chunk as base64 (client will decode)
        return jsonify({
            'chunk': base64.b64encode(chunk_data).decode(),
            'is_last': is_last,
            'total_chunks': info['total_chunks'],
            'current_chunk': chunk_index + 1,
            'transfer_speed': speed
        })
    except FileNotFoundError:
        return jsonify({'error': 'File missing on server'}), 500
    except Exception as e:
        logger.exception("Error serving chunk")
        return jsonify({'error': 'Internal server error'}), 500


@file_transfer_bp.route('/download_full/<transfer_id>')
def download_full_file(transfer_id):
    """
    Optional: allows a direct full-file download (browser-friendly).
    Streams the file from disk and returns it as an attachment.
    """
    with transfer_lock:
        info = active_transfers.get(transfer_id)

    if not info:
        return abort(404, "File not found or expired")

    try:
        return send_file(info['file_path'], as_attachment=True, attachment_filename=info['filename'])
    except Exception:
        logger.exception("Error sending full file")
        return abort(500, "Failed to send file")


@file_transfer_bp.route('/transfer_status/<transfer_id>')
def get_transfer_status(transfer_id):
    with transfer_lock:
        if transfer_id not in active_transfers:
            return jsonify({'error': 'Transfer not found or expired'}), 404
        info = active_transfers[transfer_id]
        if time.time() - info.get('created_at', 0) > TRANSFER_EXPIRY_SECONDS:
            del active_transfers[transfer_id]  # Clean up
            try:
                os.remove(info['file_path'])
            except:
                pass
            return jsonify({'error': 'Transfer expired'}), 404

    speed = 0.0
    if info.get('start_time'):
        elapsed = time.time() - info['start_time']
        if elapsed > 0:
            speed = info.get('transferred_bytes', 0) / elapsed

    return jsonify({
        'status': info.get('status'),
        'progress': info.get('progress', 0),
        'filename': info.get('filename'),
        'transfer_speed': speed,
        'downloaded_chunks': info.get('downloaded_chunks'),
        'total_chunks': info.get('total_chunks'),
        'size': info.get('size')
    })


@file_transfer_bp.route('/cleanup/<transfer_id>', methods=['DELETE'])
def cleanup_transfer(transfer_id):
    """
    Explicit delete: remove metadata and delete saved file from disk.
    """
    with transfer_lock:
        info = active_transfers.pop(transfer_id, None)

    if info:
        # delete file on disk
        try:
            if os.path.exists(info.get('file_path', '')):
                os.remove(info['file_path'])
        except Exception:
            logger.exception("Failed to delete file during cleanup")

    return jsonify({'success': True})


# Background cleanup thread that deletes expired transfers (metadata + file)
def cleanup_old_transfers():
    while True:
        now = time.time()
        expired = []
        with transfer_lock:
            for tid, info in list(active_transfers.items()):
                if now - info.get('created_at', 0) > TRANSFER_EXPIRY_SECONDS:
                    expired.append(tid)

            for tid in expired:
                info = active_transfers.pop(tid, None)
                if info:
                    try:
                        if os.path.exists(info.get('file_path', '')):
                            os.remove(info['file_path'])
                    except Exception:
                        logger.exception("Failed to delete expired file")
        time.sleep(CLEANUP_INTERVAL_SECONDS)


# start the cleanup thread once (daemon)
_thread_started_flag = False
def _start_cleanup_thread_once():
    global _thread_started_flag
    if not _thread_started_flag:
        t = threading.Thread(target=cleanup_old_transfers, daemon=True)
        t.start()
        _thread_started_flag = True

_start_cleanup_thread_once()


def init_file_transfer(app):
    """
    Call this from your application factory or app setup:
        from modules.file_transfer import init_file_transfer
        init_file_transfer(app)
    Optionally set app.config['MAX_CONTENT_LENGTH'] to override default max size.
    """
    # ensure uploads dir exists and app's max content length respected
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    app.register_blueprint(file_transfer_bp, url_prefix='/tools/file_transfer')
    # start background thread (safe to call multiple times thanks to the flag)
    _start_cleanup_thread_once()