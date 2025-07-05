from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, send_file, current_app
from flask_login import login_required, current_user
from datetime import datetime
from models import db, User, Conversation, ChatMessage, Attachment
from utils.file_upload import save_uploaded_file, delete_file
import os

chat_bp = Blueprint('chat', __name__)

@chat_bp.route('/conversations')
@login_required
def conversations():
    """List all conversations for the current user"""
    # Get conversations where user is either user1 or user2
    user_conversations = Conversation.query.filter(
        db.or_(
            Conversation.user1_id == current_user.id,
            Conversation.user2_id == current_user.id
        )
    ).order_by(Conversation.last_message_at.desc()).all()
    
    return render_template('chat/conversations.html', conversations=user_conversations)

@chat_bp.route('/conversation/<int:conversation_id>')
@login_required
def conversation_detail(conversation_id):
    """View messages within a specific conversation"""
    conversation = Conversation.query.get_or_404(conversation_id)
    
    # Check if current user is part of this conversation
    if current_user.id not in [conversation.user1_id, conversation.user2_id]:
        flash('You do not have access to this conversation.', 'error')
        return redirect(url_for('chat.conversations'))
    
    # Get messages for this conversation
    messages = ChatMessage.query.filter_by(
        conversation_id=conversation_id
    ).order_by(ChatMessage.created_at.asc()).all()
    
    # Mark messages as read for current user
    unread_messages = ChatMessage.query.filter_by(
        conversation_id=conversation_id,
        receiver_id=current_user.id,
        is_read=False
    ).all()
    
    for message in unread_messages:
        message.mark_as_read()
    
    # Get other user in conversation
    other_user = conversation.get_other_user(current_user.id)
    
    # Get all users that current user can chat with
    if current_user.user_type == 'parent':
        # Parents can chat with teachers and administrators
        available_users = User.query.filter(
            User.user_type.in_(['teacher', 'administrator']),
            User.is_active == True,
            User.id != current_user.id
        ).all()
    elif current_user.user_type == 'teacher':
        # Teachers can chat with parents and administrators
        available_users = User.query.filter(
            User.user_type.in_(['parent', 'administrator']),
            User.is_active == True,
            User.id != current_user.id
        ).all()
    elif current_user.user_type == 'administrator':
        # Administrators can chat with everyone
        available_users = User.query.filter(
            User.is_active == True,
            User.id != current_user.id
        ).all()
    else:
        available_users = []
    
    return render_template('chat/conversation_detail.html', 
                         conversation=conversation, 
                         messages=messages, 
                         other_user=other_user,
                         available_users=available_users)

@chat_bp.route('/conversation/<int:conversation_id>/send', methods=['POST'])
@login_required
def send_message(conversation_id):
    """Send a new message within a conversation"""
    conversation = Conversation.query.get_or_404(conversation_id)
    
    # Check if current user is part of this conversation
    if current_user.id not in [conversation.user1_id, conversation.user2_id]:
        return jsonify({'error': 'Access denied'}), 403
    
    message_text = request.form.get('message', '').strip()
    file = request.files.get('attachment')
    parent_message_id = request.form.get('parent_message_id')
    
    # Must have either text or file
    if not message_text and not file:
        flash('Please enter a message or attach a file.', 'error')
        return redirect(url_for('chat.conversation_detail', conversation_id=conversation_id))
    
    # Determine receiver
    receiver_id = conversation.user2_id if current_user.id == conversation.user1_id else conversation.user1_id
    
    # Handle file upload if present
    attachment_id = None
    if file and file.filename:
        file_info = save_uploaded_file(file)
        if file_info:
            # Create attachment record
            attachment = Attachment(
                filename=file_info['filename'],
                original_filename=file_info['original_filename'],
                file_path=file_info['file_path'],
                file_type=file_info['file_type'],
                file_size=file_info['file_size'],
                mime_type=file_info['mime_type'],
                uploaded_by=current_user.id
            )
            db.session.add(attachment)
            db.session.flush()  # Get the ID
            attachment_id = attachment.id
        else:
            flash('Failed to upload file. Please check file type and size.', 'error')
            return redirect(url_for('chat.conversation_detail', conversation_id=conversation_id))
    
    # Validate parent message if provided
    if parent_message_id:
        parent_message = ChatMessage.query.filter_by(
            id=parent_message_id,
            conversation_id=conversation_id
        ).first()
        if not parent_message:
            parent_message_id = None  # Invalid parent message, ignore
    
    # Create message
    message = ChatMessage(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        receiver_id=receiver_id,
        message_text=message_text if message_text else None,
        attachment_id=attachment_id,
        parent_message_id=int(parent_message_id) if parent_message_id else None
    )
    
    db.session.add(message)
    
    # Update conversation last message time
    conversation.last_message_at = datetime.utcnow()
    
    db.session.commit()
    
    flash('Message sent successfully!', 'success')
    return redirect(url_for('chat.conversation_detail', conversation_id=conversation_id))

@chat_bp.route('/start_conversation', methods=['POST'])
@login_required
def start_conversation():
    """Start a new conversation with another user"""
    other_user_id = request.form.get('user_id', type=int)
    
    if not other_user_id:
        flash('Please select a user to chat with.', 'error')
        return redirect(url_for('chat.conversations'))
    
    other_user = User.query.get_or_404(other_user_id)
    
    # Check if user can chat with this person based on roles
    can_chat = False
    if current_user.user_type == 'parent' and other_user.user_type in ['teacher', 'administrator']:
        can_chat = True
    elif current_user.user_type == 'teacher' and other_user.user_type in ['parent', 'administrator']:
        can_chat = True
    elif current_user.user_type == 'administrator':
        can_chat = True
    
    if not can_chat:
        flash('You cannot start a conversation with this user.', 'error')
        return redirect(url_for('chat.conversations'))
    
    # Check if conversation already exists
    existing_conversation = Conversation.query.filter(
        db.or_(
            db.and_(Conversation.user1_id == current_user.id, Conversation.user2_id == other_user_id),
            db.and_(Conversation.user1_id == other_user_id, Conversation.user2_id == current_user.id)
        )
    ).first()
    
    if existing_conversation:
        return redirect(url_for('chat.conversation_detail', conversation_id=existing_conversation.id))
    
    # Create new conversation
    conversation = Conversation(
        user1_id=current_user.id,
        user2_id=other_user_id
    )
    
    db.session.add(conversation)
    db.session.commit()
    
    flash(f'Started conversation with {other_user.get_full_name()}', 'success')
    return redirect(url_for('chat.conversation_detail', conversation_id=conversation.id))

@chat_bp.route('/attachment/<int:attachment_id>/download')
@login_required
def download_attachment(attachment_id):
    """Download an attachment"""
    attachment = Attachment.query.get_or_404(attachment_id)
    
    # Check if user has access to this attachment
    # User must be part of a conversation that contains a message with this attachment
    message_with_attachment = ChatMessage.query.filter_by(attachment_id=attachment_id).first()
    if not message_with_attachment:
        flash('Attachment not found.', 'error')
        return redirect(url_for('chat.conversations'))
    
    conversation = message_with_attachment.conversation
    if current_user.id not in [conversation.user1_id, conversation.user2_id]:
        flash('You do not have access to this attachment.', 'error')
        return redirect(url_for('chat.conversations'))
    
    # Check if file exists
    if not os.path.exists(attachment.file_path):
        flash('File not found on server.', 'error')
        return redirect(url_for('chat.conversation_detail', conversation_id=conversation.id))
    
    return send_file(
        attachment.file_path,
        as_attachment=True,
        download_name=attachment.original_filename,
        mimetype=attachment.mime_type
    )

@chat_bp.route('/users/search')
@login_required
def search_users():
    """Search for users to start conversations with"""
    query = request.args.get('q', '').strip()
    
    if not query:
        return jsonify([])
    
    # Filter users based on current user's role
    if current_user.user_type == 'parent':
        # Parents can chat with teachers and administrators
        users = User.query.filter(
            User.user_type.in_(['teacher', 'administrator']),
            User.is_active == True,
            User.id != current_user.id,
            db.or_(
                User.first_name.ilike(f'%{query}%'),
                User.last_name.ilike(f'%{query}%'),
                User.email.ilike(f'%{query}%')
            )
        ).limit(10).all()
    elif current_user.user_type == 'teacher':
        # Teachers can chat with parents and administrators
        users = User.query.filter(
            User.user_type.in_(['parent', 'administrator']),
            User.is_active == True,
            User.id != current_user.id,
            db.or_(
                User.first_name.ilike(f'%{query}%'),
                User.last_name.ilike(f'%{query}%'),
                User.email.ilike(f'%{query}%')
            )
        ).limit(10).all()
    elif current_user.user_type == 'administrator':
        # Administrators can chat with everyone
        users = User.query.filter(
            User.is_active == True,
            User.id != current_user.id,
            db.or_(
                User.first_name.ilike(f'%{query}%'),
                User.last_name.ilike(f'%{query}%'),
                User.email.ilike(f'%{query}%')
            )
        ).limit(10).all()
    else:
        users = []
    
    return jsonify([{
        'id': user.id,
        'name': user.get_full_name(),
        'email': user.email,
        'user_type': user.user_type,
        'image': user.image
    } for user in users])

# API routes for AJAX requests
@chat_bp.route('/api/conversations')
@login_required
def api_conversations():
    """Get conversations for current user (API endpoint)"""
    conversations = Conversation.query.filter(
        db.or_(
            Conversation.user1_id == current_user.id,
            Conversation.user2_id == current_user.id
        )
    ).order_by(Conversation.last_message_at.desc()).all()
    
    return jsonify([conv.to_dict(current_user.id) for conv in conversations])

@chat_bp.route('/api/conversation/<int:conversation_id>/messages')
@login_required
def api_conversation_messages(conversation_id):
    """Get messages for a conversation (API endpoint)"""
    conversation = Conversation.query.get_or_404(conversation_id)
    
    # Check access
    if current_user.id not in [conversation.user1_id, conversation.user2_id]:
        return jsonify({'error': 'Access denied'}), 403
    
    messages = ChatMessage.query.filter_by(
        conversation_id=conversation_id
    ).order_by(ChatMessage.created_at.asc()).all()
    
    return jsonify([message.to_dict() for message in messages])

@chat_bp.route('/api/unread_count')
@login_required
def api_unread_count():
    """Get total unread message count for current user"""
    unread_count = ChatMessage.query.filter_by(
        receiver_id=current_user.id,
        is_read=False
    ).count()
    
    return jsonify({'unread_count': unread_count})