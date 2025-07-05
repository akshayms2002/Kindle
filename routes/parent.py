from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, Child, Complaint, Announcement, Enquiry
from datetime import datetime, timedelta

parent_bp = Blueprint('parent', __name__)

@parent_bp.route('/dashboard')
@login_required
def dashboard():
    """Parent dashboard"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    children = Child.query.filter_by(guardian_id=current_user.id).all()
    recent_announcements = Announcement.query.filter(
        Announcement.is_active == True
    ).order_by(Announcement.publish_date.desc()).limit(5).all()
    
    return render_template('parent/dashboard.html', 
                         children=children, 
                         announcements=recent_announcements)

@parent_bp.route('/children')
@login_required
def children():
    """View all children"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    children = Child.query.filter_by(guardian_id=current_user.id).all()
    return render_template('parent/children.html', children=children)

@parent_bp.route('/complaints')
@login_required
def complaints():
    """View parent's complaints with advanced filtering and pagination"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters from request
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    status_filter = request.args.get('status')
    search_text = request.args.get('search')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    sort_by = request.args.get('sort_by', 'reported_date')
    sort_order = request.args.get('sort_order', 'desc')
    
    # Base query for complaints by current parent
    query = Complaint.query.filter_by(parent_id=current_user.id)
    
    # Apply filters if provided
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Complaint.reported_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(Complaint.reported_date < to_date_obj)
        except ValueError:
            pass
    
    if status_filter:
        query = query.filter(Complaint.status == status_filter)
    
    if search_text:
        search_pattern = f"%{search_text}%"
        query = query.filter(
            db.or_(
                Complaint.subject.ilike(search_pattern),
                Complaint.body.ilike(search_pattern)
            )
        )
    
    # Apply sorting
    if sort_by == 'subject':
        order_column = Complaint.subject
    elif sort_by == 'body':
        order_column = Complaint.body
    elif sort_by == 'status':
        order_column = Complaint.status
    else:  # default to reported_date
        order_column = Complaint.reported_date
    
    if sort_order == 'desc':
        order_column = order_column.desc()
    
    query = query.order_by(order_column)
    
    # Get all complaints for the template (for client-side processing)
    complaints = query.all()
    
    return render_template('parent/complaints.html', complaints=complaints)

@parent_bp.route('/complaints/new', methods=['GET', 'POST'])
@login_required
def new_complaint():
    """Create new complaint"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        try:
            complaint = Complaint(
                parent_id=current_user.id,
                subject=request.form.get('subject'),
                body=request.form.get('body')
            )
            
            db.session.add(complaint)
            db.session.commit()
            
            flash('Complaint submitted successfully. We will review it within 48 hours.', 'success')
            return redirect(url_for('parent.complaints'))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while submitting your complaint. Please try again.', 'error')
    
    return render_template('parent/new_complaint.html')

@parent_bp.route('/complaints/<int:complaint_id>')
@login_required
def view_complaint(complaint_id):
    """View specific complaint details"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    complaint = Complaint.query.filter_by(
        id=complaint_id, 
        parent_id=current_user.id
    ).first_or_404()
    
    return render_template('parent/view_complaint.html', complaint=complaint)

@parent_bp.route('/complaints/<int:complaint_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_complaint(complaint_id):
    """Edit existing complaint (only if pending)"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    complaint = Complaint.query.filter_by(
        id=complaint_id, 
        parent_id=current_user.id,
        status='pending'
    ).first_or_404()
    
    if request.method == 'POST':
        try:
            complaint.subject = request.form.get('subject')
            complaint.body = request.form.get('body')
            
            db.session.commit()
            
            flash('Complaint updated successfully.', 'success')
            return redirect(url_for('parent.complaints'))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while updating your complaint. Please try again.', 'error')
    
    return render_template('parent/edit_complaint.html', complaint=complaint)

@parent_bp.route('/announcements')
@login_required
def announcements():
    """View announcements for parents with advanced filtering"""
    if current_user.user_type != 'parent':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters from request
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    announcement_type = request.args.get('type')
    sender_role = request.args.get('sender_role')
    priority = request.args.get('priority')
    search_text = request.args.get('search')
    
    # Base query for announcements visible to parents
    query = Announcement.query.filter(Announcement.is_active == True)
    
    # Apply filters if provided
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Announcement.publish_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(Announcement.publish_date < to_date_obj)
        except ValueError:
            pass
    
    if announcement_type:
        query = query.filter(Announcement.announcement_type == announcement_type)
    
    if sender_role:
        query = query.join(Announcement.sender).filter(db.text(f"users.user_type = '{sender_role}'"))
    
    if priority == 'urgent':
        query = query.filter(Announcement.is_urgent == True)
    elif priority == 'normal':
        query = query.filter(Announcement.is_urgent == False)
    
    if search_text:
        search_pattern = f"%{search_text}%"
        query = query.filter(
            db.or_(
                Announcement.title.ilike(search_pattern),
                Announcement.content.ilike(search_pattern)
            )
        )
    
    # Order by date (newest first) by default
    announcements = query.order_by(Announcement.publish_date.desc()).all()
    
    return render_template('parent/announcements.html', announcements=announcements)

@parent_bp.route('/enquiry', methods=['POST'])
@login_required
def submit_enquiry():
    """Submit a new enquiry"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    try:
        enquiry = Enquiry(
            sender_id=current_user.id,
            message=request.form.get('message'),
            category=request.form.get('subject')
        )
        
        db.session.add(enquiry)
        db.session.commit()
        
        flash('Your enquiry has been submitted successfully. We will respond within 24 hours.', 'success')
        return redirect(url_for('parent.dashboard'))
        
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while submitting your enquiry. Please try again.', 'error')
        return redirect(url_for('parent.dashboard'))

# API routes for AJAX requests
@parent_bp.route('/api/children')
@login_required
def api_children():
    """Get children for current parent"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    children = Child.query.filter_by(guardian_id=current_user.id).all()
    return jsonify([child.to_dict() for child in children])

@parent_bp.route('/api/complaints')
@login_required
def api_complaints():
    """Get filtered complaints for current parent"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    # Get filter parameters
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    status_filter = request.args.get('status')
    search_text = request.args.get('search')
    sort_by = request.args.get('sort_by', 'reported_date')
    sort_order = request.args.get('sort_order', 'desc')
    
    # Base query
    query = Complaint.query.filter_by(parent_id=current_user.id)
    
    # Apply filters
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Complaint.reported_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(Complaint.reported_date < to_date_obj)
        except ValueError:
            pass
    
    if status_filter:
        query = query.filter(Complaint.status == status_filter)
    
    if search_text:
        search_pattern = f"%{search_text}%"
        query = query.filter(
            db.or_(
                Complaint.subject.ilike(search_pattern),
                Complaint.body.ilike(search_pattern)
            )
        )
    
    # Apply sorting
    if sort_by == 'subject':
        order_column = Complaint.subject
    elif sort_by == 'body':
        order_column = Complaint.body
    elif sort_by == 'status':
        order_column = Complaint.status
    else:  # default to reported_date
        order_column = Complaint.reported_date
    
    if sort_order == 'desc':
        order_column = order_column.desc()
    
    query = query.order_by(order_column)
    complaints = query.all()
    
    return jsonify([complaint.to_dict() for complaint in complaints])

@parent_bp.route('/api/complaint/<int:complaint_id>')
@login_required
def api_complaint_details(complaint_id):
    """Get specific complaint details"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    complaint = Complaint.query.filter_by(
        id=complaint_id, 
        parent_id=current_user.id
    ).first_or_404()
    
    return jsonify(complaint.to_dict())

@parent_bp.route('/api/announcements')
@login_required
def api_announcements():
    """Get filtered announcements for parents"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    # Get filter parameters
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    announcement_type = request.args.get('type')
    sender_role = request.args.get('sender_role')
    priority = request.args.get('priority')
    search_text = request.args.get('search')
    sort_by = request.args.get('sort_by', 'date_desc')
    
    # Base query
    query = Announcement.query.filter(Announcement.is_active == True)
    
    # Apply filters
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d')
            query = query.filter(Announcement.publish_date >= from_date_obj)
        except ValueError:
            pass
    
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(Announcement.publish_date < to_date_obj)
        except ValueError:
            pass
    
    if announcement_type:
        query = query.filter(Announcement.announcement_type == announcement_type)
    
    if sender_role:
        query = query.join(Announcement.sender).filter(db.text(f"users.user_type = '{sender_role}'"))
    
    if priority == 'urgent':
        query = query.filter(Announcement.is_urgent == True)
    elif priority == 'normal':
        query = query.filter(Announcement.is_urgent == False)
    
    if search_text:
        search_pattern = f"%{search_text}%"
        query = query.filter(
            db.or_(
                Announcement.title.ilike(search_pattern),
                Announcement.content.ilike(search_pattern)
            )
        )
    
    # Apply sorting
    if sort_by == 'date_asc':
        query = query.order_by(Announcement.publish_date.asc())
    elif sort_by == 'title_asc':
        query = query.order_by(Announcement.title.asc())
    elif sort_by == 'title_desc':
        query = query.order_by(Announcement.title.desc())
    elif sort_by == 'type':
        query = query.order_by(Announcement.announcement_type.asc())
    elif sort_by == 'urgent':
        query = query.order_by(Announcement.is_urgent.desc(), Announcement.publish_date.desc())
    else:  # default: date_desc
        query = query.order_by(Announcement.publish_date.desc())
    
    announcements = query.all()
    return jsonify([announcement.to_dict() for announcement in announcements])

@parent_bp.route('/api/stats')
@login_required
def api_stats():
    """Get dashboard statistics for parent"""
    if current_user.user_type != 'parent':
        return jsonify({'error': 'Access denied'}), 403
    
    children_count = Child.query.filter_by(guardian_id=current_user.id).count()
    announcements_count = Announcement.query.filter(Announcement.is_active == True).count()
    complaints_count = Complaint.query.filter_by(parent_id=current_user.id).count()
    pending_complaints = Complaint.query.filter_by(
        parent_id=current_user.id, 
        status='pending'
    ).count()
    resolved_complaints = Complaint.query.filter_by(
        parent_id=current_user.id, 
        status='resolved'
    ).count()
    
    stats = {
        'children_count': children_count,
        'announcements_count': announcements_count,
        'complaints_count': complaints_count,
        'pending_complaints': pending_complaints,
        'resolved_complaints': resolved_complaints
    }
    
    return jsonify(stats)