import os
import uuid
from werkzeug.utils import secure_filename
from flask import current_app
import mimetypes

# File type configurations
ALLOWED_EXTENSIONS = {
    'image': {'jpg', 'jpeg', 'png', 'gif'},
    'document': {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt'},
    'video': {'mp4', 'mov', 'avi', 'wmv'},
    'audio': {'mp3', 'wav', 'ogg', 'm4a'}
}

MAX_FILE_SIZES = {
    'image': 10 * 1024 * 1024,    # 10MB
    'document': 20 * 1024 * 1024,  # 20MB
    'video': 50 * 1024 * 1024,     # 50MB
    'audio': 10 * 1024 * 1024      # 10MB
}

def get_file_type(filename):
    """Determine file type based on extension"""
    if '.' not in filename:
        return None
    
    extension = filename.rsplit('.', 1)[1].lower()
    
    for file_type, extensions in ALLOWED_EXTENSIONS.items():
        if extension in extensions:
            return file_type
    
    return None

def is_allowed_file(filename, file_type=None):
    """Check if file is allowed based on extension"""
    if not filename or '.' not in filename:
        return False
    
    extension = filename.rsplit('.', 1)[1].lower()
    
    if file_type:
        return extension in ALLOWED_EXTENSIONS.get(file_type, set())
    
    # Check if extension is in any allowed category
    for extensions in ALLOWED_EXTENSIONS.values():
        if extension in extensions:
            return True
    
    return False

def validate_file_size(file_size, file_type):
    """Validate file size based on type"""
    max_size = MAX_FILE_SIZES.get(file_type, 0)
    return file_size <= max_size

def generate_unique_filename(original_filename):
    """Generate a unique filename while preserving extension"""
    if '.' in original_filename:
        name, extension = original_filename.rsplit('.', 1)
        return f"{uuid.uuid4().hex}.{extension.lower()}"
    else:
        return f"{uuid.uuid4().hex}"

def save_uploaded_file(file, upload_folder=None):
    """
    Save uploaded file and return file info
    
    Args:
        file: FileStorage object from request.files
        upload_folder: Custom upload folder (optional)
    
    Returns:
        dict: File information including path, type, size, etc.
        None: If file validation fails
    """
    if not file or not file.filename:
        return None
    
    # Use default upload folder if not specified
    if not upload_folder:
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/uploads')
    
    # Ensure upload folder exists
    os.makedirs(upload_folder, exist_ok=True)
    
    # Validate file
    original_filename = secure_filename(file.filename)
    file_type = get_file_type(original_filename)
    
    if not file_type or not is_allowed_file(original_filename, file_type):
        return None
    
    # Check file size
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)  # Reset file pointer
    
    if not validate_file_size(file_size, file_type):
        return None
    
    # Generate unique filename
    unique_filename = generate_unique_filename(original_filename)
    file_path = os.path.join(upload_folder, unique_filename)
    
    # Save file
    try:
        file.save(file_path)
    except Exception as e:
        print(f"Error saving file: {e}")
        return None
    
    # Get MIME type
    mime_type, _ = mimetypes.guess_type(original_filename)
    if not mime_type:
        mime_type = 'application/octet-stream'
    
    return {
        'filename': unique_filename,
        'original_filename': original_filename,
        'file_path': file_path,
        'file_type': file_type,
        'file_size': file_size,
        'mime_type': mime_type
    }

def delete_file(file_path):
    """Delete a file from the filesystem"""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
    except Exception as e:
        print(f"Error deleting file {file_path}: {e}")
    return False

def get_file_info(file_path):
    """Get information about a file"""
    if not os.path.exists(file_path):
        return None
    
    try:
        stat = os.stat(file_path)
        filename = os.path.basename(file_path)
        file_type = get_file_type(filename)
        mime_type, _ = mimetypes.guess_type(filename)
        
        return {
            'filename': filename,
            'file_path': file_path,
            'file_type': file_type,
            'file_size': stat.st_size,
            'mime_type': mime_type or 'application/octet-stream',
            'created_at': stat.st_ctime,
            'modified_at': stat.st_mtime
        }
    except Exception as e:
        print(f"Error getting file info for {file_path}: {e}")
        return None