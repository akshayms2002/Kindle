from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, send_file, make_response
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from models import db, User, Child, Complaint, Enquiry, Announcement, Assessment, Conversation, ChatMessage, Attachment
from utils.reports import report_generator
import io

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/dashboard')
@login_required
def dashboard():
    """Administrator dashboard with comprehensive statistics"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Fetch comprehensive statistics
    stats = {
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'total_children': Child.query.count(),
        'pending_complaints': Complaint.query.filter_by(status='pending').count(),
        'resolved_complaints': Complaint.query.filter_by(status='resolved').count(),
        'pending_enquiries': Enquiry.query.filter_by(status='pending').count(),
        'responded_enquiries': Enquiry.query.filter_by(status='responded').count(),
        'active_announcements': Announcement.query.filter_by(is_active=True).count()
    }
    
    return render_template('admin/dashboard.html', stats=stats)

@admin_bp.route('/users')
@login_required
def users():
    """Manage all users"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=users)

@admin_bp.route('/users/<int:user_id>/toggle-status', methods=['POST'])
@login_required
def toggle_user_status(user_id):
    """Toggle user active status"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    user = User.query.get_or_404(user_id)
    
    # Prevent deactivating the last administrator
    if user.user_type == 'administrator' and user.is_active:
        admin_count = User.query.filter_by(user_type='administrator', is_active=True).count()
        if admin_count <= 1:
            return jsonify({'error': 'Cannot deactivate the last active administrator'}), 400
    
    user.is_active = not user.is_active
    user.updated_at = datetime.utcnow()
    db.session.commit()
    
    status = 'activated' if user.is_active else 'deactivated'
    return jsonify({
        'success': True, 
        'status': status,
        'message': f'User {user.get_full_name()} has been {status}',
        'is_active': user.is_active
    })

@admin_bp.route('/users/<int:user_id>/check-dependencies', methods=['GET'])
@login_required
def check_user_dependencies(user_id):
    """Check what data will be affected by deleting this user"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    user = User.query.get(user_id)
    if user is None:
        return jsonify({'error': 'User not found'}), 404
    # --- END OF ADDITION ---

    # Prevent deletion of the last administrator
    if user.user_type == 'administrator':
        admin_count = User.query.filter_by(user_type='administrator').count()
        if admin_count <= 1:
            return jsonify({
                'error': 'Cannot delete the last administrator',
                'can_delete': False
            }), 400
    
    dependencies = {
        'user_info': {
            'id': user.id,
            'name': user.get_full_name(),
            'email': user.email,
            'user_type': user.user_type,
            'created_at': user.created_at.strftime('%Y-%m-%d'),
            'is_active': user.is_active
        },
        'can_delete': True,
        'dependencies': {}
    }
    
    # Check for children (if parent)
    if user.user_type == 'parent':
        children = Child.query.filter_by(guardian_id=user.id).all()
        if children:
            dependencies['dependencies']['children'] = {
                'count': len(children),
                'items': [
                    {
                        'id': child.id,
                        'name': child.get_full_name(),
                        'age': child.get_age_in_years(),
                        'created_at': child.created_at.strftime('%Y-%m-%d')
                    } for child in children
                ]
            }
    
    # Check for complaints
    complaints = Complaint.query.filter_by(parent_id=user.id).all()
    if complaints:
        dependencies['dependencies']['complaints'] = {
            'count': len(complaints),
            'pending': len([c for c in complaints if c.status == 'pending']),
            'resolved': len([c for c in complaints if c.status == 'resolved']),
            'items': [
                {
                    'id': complaint.id,
                    'subject': complaint.subject,
                    'status': complaint.status,
                    'reported_date': complaint.reported_date.strftime('%Y-%m-%d')
                } for complaint in complaints[:5]  # Show only first 5
            ]
        }
    
    # Check for assessments (if teacher)
    if user.user_type == 'teacher':
        assessments = Assessment.query.filter_by(assessor_id=user.id).all()
        if assessments:
            dependencies['dependencies']['assessments'] = {
                'count': len(assessments),
                'items': [
                    {
                        'id': assessment.id,
                        'title': assessment.title,
                        'child_name': assessment.child.get_full_name() if assessment.child else 'Unknown',
                        'status': assessment.status,
                        'created_at': assessment.created_at.strftime('%Y-%m-%d')
                    } for assessment in assessments[:5]  # Show only first 5
                ]
            }
    
    # Check for announcements
    announcements = Announcement.query.filter_by(sender_id=user.id).all()
    if announcements:
        dependencies['dependencies']['announcements'] = {
            'count': len(announcements),
            'active': len([a for a in announcements if a.is_active]),
            'items': [
                {
                    'id': announcement.id,
                    'title': announcement.title,
                    'type': announcement.announcement_type,
                    'is_active': announcement.is_active,
                    'created_at': announcement.created_at.strftime('%Y-%m-%d')
                } for announcement in announcements[:5]  # Show only first 5
            ]
        }
    
    # Check for enquiries
    enquiries = Enquiry.query.filter_by(sender_id=user.id).all()
    if enquiries:
        dependencies['dependencies']['enquiries'] = {
            'count': len(enquiries),
            'items': [
                {
                    'id': enquiry.id,
                    'message': enquiry.message[:100] + '...' if len(enquiry.message) > 100 else enquiry.message,
                    'status': enquiry.status,
                    'created_at': enquiry.enquiry_date.strftime('%Y-%m-%d')
                } for enquiry in enquiries[:5]  # Show only first 5
            ]
        }
    
    # Check for enquiry responses (if teacher/admin)
    if user.user_type in ['teacher', 'administrator']:
        responded_enquiries = Enquiry.query.filter_by(responded_by=user.id).all()
        if responded_enquiries:
            dependencies['dependencies']['enquiry_responses'] = {
                'count': len(responded_enquiries),
                'items': [
                    {
                        'id': enquiry.id,
                        'original_message': enquiry.message[:50] + '...' if len(enquiry.message) > 50 else enquiry.message,
                        'response': enquiry.response[:100] + '...' if enquiry.response and len(enquiry.response) > 100 else enquiry.response,
                        'responded_date': enquiry.responded_date.strftime('%Y-%m-%d') if enquiry.responded_date else None
                    } for enquiry in responded_enquiries[:5]  # Show only first 5
                ]
            }
    
    # Check for chat conversations
    conversations = Conversation.query.filter(
        db.or_(
            Conversation.user1_id == user.id,
            Conversation.user2_id == user.id
        )
    ).all()
    if conversations:
        dependencies['dependencies']['conversations'] = {
            'count': len(conversations),
            'items': [
                {
                    'id': conversation.id,
                    'other_user': conversation.get_other_user(user.id).get_full_name(),
                    'created_at': conversation.created_at.strftime('%Y-%m-%d'),
                    'message_count': len(conversation.messages)
                } for conversation in conversations[:5]  # Show only first 5
            ]
        }
    
    # Check for uploaded attachments
    attachments = Attachment.query.filter_by(uploaded_by=user.id).all()
    if attachments:
        dependencies['dependencies']['attachments'] = {
            'count': len(attachments),
            'items': [
                {
                    'id': attachment.id,
                    'filename': attachment.original_filename,
                    'file_type': attachment.file_type,
                    'created_at': attachment.created_at.strftime('%Y-%m-%d')
                } for attachment in attachments[:5]  # Show only first 5
            ]
        }
    
    return jsonify(dependencies)

@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    """Delete a user and all associated data"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    user = User.query.get_or_404(user_id)
    
    # Prevent deletion of the last administrator
    if user.user_type == 'administrator':
        admin_count = User.query.filter_by(user_type='administrator').count()
        if admin_count <= 1:
            return jsonify({'error': 'Cannot delete the last administrator'}), 400
    
    # Prevent self-deletion
    if user.id == current_user.id:
        return jsonify({'error': 'You cannot delete your own account'}), 400
    
    try:
        user_name = user.get_full_name()
        
        # Delete associated data in the correct order to avoid foreign key constraints
        
        # 1. Delete chat-related data first (most dependent)
        # Delete attachments uploaded by this user
        attachments = Attachment.query.filter_by(uploaded_by=user.id).all()
        for attachment in attachments:
            # Delete the physical file if it exists
            try:
                if os.path.exists(attachment.file_path):
                    os.remove(attachment.file_path)
            except:
                pass  # Continue even if file deletion fails
            db.session.delete(attachment)
        
        # Delete conversations where this user is involved
        # This will cascade delete all messages in those conversations
        conversations = Conversation.query.filter(
            db.or_(
                Conversation.user1_id == user.id,
                Conversation.user2_id == user.id
            )
        ).all()
        for conversation in conversations:
            db.session.delete(conversation)
        
        # 2. Delete children (if parent) - this will cascade to assessments
        if user.user_type == 'parent':
            children = Child.query.filter_by(guardian_id=user.id).all()
            for child in children:
                # Delete assessments for this child
                Assessment.query.filter_by(child_id=child.id).delete()
                db.session.delete(child)
        
        # 3. Delete assessments created by this user (if teacher)
        if user.user_type == 'teacher':
            Assessment.query.filter_by(assessor_id=user.id).delete()
        
        # 4. Delete complaints
        Complaint.query.filter_by(parent_id=user.id).delete()
        
        # 5. Delete announcements
        Announcement.query.filter_by(sender_id=user.id).delete()
        
        # 6. Update enquiries to remove foreign key references
        # Set responded_by to NULL for enquiries this user responded to
        Enquiry.query.filter_by(responded_by=user.id).update({'responded_by': None})
        
        # Delete enquiries sent by this user
        Enquiry.query.filter_by(sender_id=user.id).delete()
        
        # 7. Finally, delete the user
        db.session.delete(user)
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'User {user_name} and all associated data have been permanently deleted'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to delete user: {str(e)}'}), 500

@admin_bp.route('/complaints')
@login_required
def complaints():
    """Manage all complaints with filtering"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    status_filter = request.args.get('status')
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    search = request.args.get('search')
    
    # Base query
    query = Complaint.query
    
    # Apply filters
    if status_filter:
        query = query.filter(Complaint.status == status_filter)
    
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Complaint.reported_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d')
            query = query.filter(Complaint.reported_date <= to_date_obj)
        except ValueError:
            pass
    
    if search:
        search_pattern = f"%{search}%"
        query = query.filter(
            db.or_(
                Complaint.subject.ilike(search_pattern),
                Complaint.body.ilike(search_pattern)
            )
        )
    
    complaints = query.order_by(Complaint.reported_date.desc()).all()
    return render_template('admin/complaints.html', complaints=complaints)

@admin_bp.route('/complaints/<int:complaint_id>/resolve', methods=['POST'])
@login_required
def resolve_complaint(complaint_id):
    """Resolve a complaint"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    complaint = Complaint.query.get_or_404(complaint_id)
    
    complaint.status = 'resolved'
    complaint.resolved_by = current_user.id
    complaint.resolved_date = datetime.utcnow()
    complaint.resolution_notes = request.form.get('resolution_notes')
    
    db.session.commit()
    
    flash('Complaint resolved successfully', 'success')
    return redirect(url_for('admin.complaints'))

@admin_bp.route('/complaints/<int:complaint_id>/update-status', methods=['POST'])
@login_required
def update_complaint_status(complaint_id):
    """Update complaint status"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    complaint = Complaint.query.get_or_404(complaint_id)
    new_status = request.json.get('status')
    
    if new_status in ['pending', 'resolved', 'deleted']:
        complaint.status = new_status
        if new_status == 'resolved':
            complaint.resolved_by = current_user.id
            complaint.resolved_date = datetime.utcnow()
        
        db.session.commit()
        return jsonify({'success': True, 'status': new_status})
    
    return jsonify({'error': 'Invalid status'}), 400

@admin_bp.route('/enquiries')
@login_required
def enquiries():
    """Manage all enquiries with filtering"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    status_filter = request.args.get('status')
    priority_filter = request.args.get('priority')
    category_filter = request.args.get('category')
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    search = request.args.get('search')
    
    # Base query
    query = Enquiry.query
    
    # Apply filters
    if status_filter:
        query = query.filter(Enquiry.status == status_filter)
    
    if priority_filter:
        query = query.filter(Enquiry.priority == priority_filter)
    
    if category_filter:
        query = query.filter(Enquiry.category == category_filter)
    
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Enquiry.enquiry_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d')
            query = query.filter(Enquiry.enquiry_date <= to_date_obj)
        except ValueError:
            pass
    
    if search:
        search_pattern = f"%{search}%"
        query = query.filter(Enquiry.message.ilike(search_pattern))
    
    enquiries = query.order_by(Enquiry.enquiry_date.desc()).all()
    return render_template('admin/enquiries.html', enquiries=enquiries)

@admin_bp.route('/enquiries/<int:enquiry_id>/respond', methods=['POST'])
@login_required
def respond_enquiry(enquiry_id):
    """Respond to an enquiry"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    enquiry = Enquiry.query.get_or_404(enquiry_id)
    
    enquiry.response = request.form.get('response')
    enquiry.responded_by = current_user.id
    enquiry.responded_date = datetime.utcnow()
    enquiry.status = 'responded'
    
    # Check if should close after response
    if request.form.get('close_after_response'):
        enquiry.status = 'closed'
    
    db.session.commit()
    
    flash('Response sent successfully', 'success')
    return redirect(url_for('admin.enquiries'))

@admin_bp.route('/announcements')
@login_required
def announcements():
    """Manage all announcements with filtering"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    type_filter = request.args.get('type')
    status_filter = request.args.get('status')
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    search = request.args.get('search')
    
    # Base query
    query = Announcement.query
    
    # Apply filters
    if type_filter:
        query = query.filter(Announcement.announcement_type == type_filter)
    
    if status_filter:
        if status_filter == 'published':
            query = query.filter(Announcement.is_active == True)
        elif status_filter == 'draft':
            query = query.filter(Announcement.is_active == False)
    
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Announcement.publish_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d')
            query = query.filter(Announcement.publish_date <= to_date_obj)
        except ValueError:
            pass
    
    if search:
        search_pattern = f"%{search}%"
        query = query.filter(
            db.or_(
                Announcement.title.ilike(search_pattern),
                Announcement.content.ilike(search_pattern)
            )
        )
    
    announcements = query.order_by(Announcement.created_at.desc()).all()
    return render_template('admin/announcements.html', announcements=announcements)

@admin_bp.route('/announcements/new', methods=['GET', 'POST'])
@login_required
def new_announcement():
    """Create new announcement"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        # Parse publication date
        publish_date = request.form.get('publish_date')
        if publish_date:
            try:
                publish_date = datetime.fromisoformat(publish_date)
            except ValueError:
                publish_date = datetime.utcnow()
        else:
            publish_date = datetime.utcnow()
        
        # Determine if it's a draft
        save_as_draft = request.form.get('save_as_draft')
        is_active = not bool(save_as_draft)
        
        announcement = Announcement(
            title=request.form.get('title'),
            content=request.form.get('content'),
            sender_id=current_user.id,
            announcement_type=request.form.get('announcement_type', 'general'),
            is_urgent=bool(request.form.get('is_urgent')),
            is_active=is_active,
            publish_date=publish_date
        )
        
        db.session.add(announcement)
        db.session.commit()
        
        status = 'saved as draft' if save_as_draft else 'published'
        flash(f'Announcement {status} successfully', 'success')
        return redirect(url_for('admin.announcements'))
    
    return render_template('admin/new_announcement.html')

@admin_bp.route('/announcements/<int:announcement_id>/toggle', methods=['POST'])
@login_required
def toggle_announcement(announcement_id):
    """Toggle announcement active status"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    announcement = Announcement.query.get_or_404(announcement_id)
    announcement.is_active = not announcement.is_active
    db.session.commit()
    
    status = 'published' if announcement.is_active else 'unpublished'
    flash(f'Announcement has been {status}', 'success')
    return jsonify({'success': True, 'status': status})

@admin_bp.route('/announcements/<int:announcement_id>/delete', methods=['POST'])
@login_required
def delete_announcement(announcement_id):
    """Delete an announcement"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    announcement = Announcement.query.get_or_404(announcement_id)
    
    try:
        db.session.delete(announcement)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Announcement deleted successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to delete announcement'}), 500

@admin_bp.route('/children')
@login_required
def children():
    """View all children"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    children = Child.query.order_by(Child.created_at.desc()).all()
    return render_template('admin/children.html', children=children)

# Reports Routes
@admin_bp.route('/reports')
@login_required
def reports():
    """Reports overview page"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    return render_template('admin/reports/overview.html')

@admin_bp.route('/reports/complaints')
@login_required
def complaints_report():
    """Complaints report page"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status')
    search_query = request.args.get('search')
    
    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    # Generate report data
    report_data = report_generator.get_complaints_data(
        start_date=start_date_obj,
        end_date=end_date_obj,
        status_filter=status_filter,
        search_query=search_query
    )
    
    # Generate charts
    status_chart = report_generator.generate_chart_base64(
        report_data['status_breakdown'], 
        'pie', 
        'Complaints by Status'
    )
    
    monthly_chart = report_generator.generate_chart_base64(
        report_data['monthly_trend'], 
        'line', 
        'Monthly Complaint Trend'
    )
    
    return render_template('admin/reports/complaints.html', 
                         report_data=report_data,
                         status_chart=status_chart,
                         monthly_chart=monthly_chart,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date,
                             'status': status_filter,
                             'search': search_query
                         })

@admin_bp.route('/reports/announcements')
@login_required
def announcements_report():
    """Announcements report page"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    type_filter = request.args.get('type')
    search_query = request.args.get('search')
    
    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    #  Generate report data
    report_data = report_generator.get_announcements_data(
        start_date=start_date_obj,
        end_date=end_date_obj,
        type_filter=type_filter,
        search_query=search_query
    )
    
    # Generate charts
    type_chart = report_generator.generate_chart_base64(
        report_data['type_breakdown'], 
        'bar', 
        'Announcements by Type'
    )
    
    monthly_chart = report_generator.generate_chart_base64(
        report_data['monthly_trend'], 
        'line', 
        'Monthly Announcement Trend'
    )
    
    return render_template('admin/reports/announcements.html', 
                         report_data=report_data,
                         type_chart=type_chart,
                         monthly_chart=monthly_chart,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date,
                             'type': type_filter,
                             'search': search_query
                         })

@admin_bp.route('/reports/users')
@login_required
def users_report():
    """Users report page"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    user_type_filter = request.args.get('user_type')
    status_filter = request.args.get('status')
    
    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    # Generate report data
    report_data = report_generator.get_users_data(
        start_date=start_date_obj,
        end_date=end_date_obj,
        user_type_filter=user_type_filter,
        status_filter=status_filter
    )
    
    # Generate charts
    type_chart = report_generator.generate_chart_base64(
        report_data['type_breakdown'], 
        'pie', 
        'Users by Type'
    )
    
    registration_chart = report_generator.generate_chart_base64(
        report_data['monthly_registrations'], 
        'bar', 
        'Monthly User Registrations'
    )
    
    return render_template('admin/reports/users.html', 
                         report_data=report_data,
                         type_chart=type_chart,
                         registration_chart=registration_chart,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date,
                             'user_type': user_type_filter,
                             'status': status_filter
                         })

@admin_bp.route('/reports/system')
@login_required
def system_report():
    """System performance report page"""
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    # Generate report data
    report_data = report_generator.get_system_performance_data(
        start_date=start_date_obj,
        end_date=end_date_obj
    )
    
    # Generate activity chart
    activity_data = {date: data['total'] for date, data in report_data['daily_activity'].items()}
    activity_chart = report_generator.generate_chart_base64(
        activity_data, 
        'line', 
        'Daily System Activity (Last 30 Days)'
    )
    
    return render_template('admin/reports/system.html', 
                         report_data=report_data,
                         activity_chart=activity_chart,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date
                         })

# Export Routes
@admin_bp.route('/reports/<report_type>/export/<format>')
@login_required
def export_report(report_type, format):
    """Export report in specified format"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status')
    type_filter = request.args.get('type')
    user_type_filter = request.args.get('user_type')
    search_query = request.args.get('search')
    
    # Convert date strings to datetime objects
    start_date_obj = None
    end_date_obj = None
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        except ValueError:
            pass
    
    # Generate report data based on type
    if report_type == 'complaints':
        data = report_generator.get_complaints_data(
            start_date=start_date_obj,
            end_date=end_date_obj,
            status_filter=status_filter,
            search_query=search_query
        )
    elif report_type == 'announcements':
        data = report_generator.get_announcements_data(
            start_date=start_date_obj,
            end_date=end_date_obj,
            type_filter=type_filter,
            search_query=search_query
        )
    elif report_type == 'users':
        data = report_generator.get_users_data(
            start_date=start_date_obj,
            end_date=end_date_obj,
            user_type_filter=user_type_filter,
            status_filter=status_filter
        )
    elif report_type == 'system':
        data = report_generator.get_system_performance_data(
            start_date=start_date_obj,
            end_date=end_date_obj
        )
    else:
        return jsonify({'error': 'Invalid report type'}), 400
    
    # Generate filename
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{report_type}_report_{timestamp}"
    
    # Export based on format
    if format == 'csv':
        content = report_generator.export_to_csv(data, filename, report_type)
        response = make_response(content)
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}.csv'
        return response
    
    elif format == 'xlsx':
        content = report_generator.export_to_excel(data, filename, report_type)
        response = make_response(content)
        response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}.xlsx'
        return response
    
    elif format == 'pdf':
        content = report_generator.export_to_pdf(data, filename, report_type)
        response = make_response(content)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}.pdf'
        return response
    
    else:
        return jsonify({'error': 'Invalid export format'}), 400

# API routes for AJAX requests
@admin_bp.route('/api/announcements')
@login_required
def api_announcements():
    """Get announcements for current user"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    announcements = Announcement.query.filter(
        Announcement.is_active == True
    ).order_by(Announcement.publish_date.desc()).all()
    
    return jsonify([announcement.to_dict() for announcement in announcements])

@admin_bp.route('/api/stats')
@login_required
def api_stats():
    """Get dashboard statistics"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    stats = {
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'total_children': Child.query.count(),
        'pending_complaints': Complaint.query.filter_by(status='pending').count(),
        'resolved_complaints': Complaint.query.filter_by(status='resolved').count(),
        'pending_enquiries': Enquiry.query.filter_by(status='pending').count(),
        'responded_enquiries': Enquiry.query.filter_by(status='responded').count(),
        'active_announcements': Announcement.query.filter_by(is_active=True).count()
    }
    
    return jsonify(stats)

@admin_bp.route('/api/complaints/export')
@login_required
def export_complaints():
    """Export complaints to CSV"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    # Implementation for CSV export would go here
    # For now, return a success message
    return jsonify({'success': True, 'message': 'Export functionality will be implemented'})

@admin_bp.route('/api/users/export')
@login_required
def export_users():
    """Export users to CSV"""
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403
    
    # Implementation for CSV export would go here
    # For now, return a success message
    return jsonify({'success': True, 'message': 'Export functionality will be implemented'})