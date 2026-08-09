from flask import Blueprint, current_app, render_template, request, jsonify, redirect, url_for, flash, send_file, make_response
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from models import db, User, Child, Complaint, Announcement, Assessment, Conversation, ChatMessage, Attachment
from routes import parent
from utils.reports import report_generator
from datetime import date

import os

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
from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required
from models import User, db

@admin_bp.route('/announcements/<int:announcement_id>', methods=['GET'])
@login_required
def get_announcement_details(announcement_id):
    announcement = Announcement.query.get_or_404(announcement_id)

    return jsonify({
        'id': announcement.id,
        'title': announcement.title,
        'content': announcement.content,
        'type': announcement.announcement_type,
        'is_active': announcement.is_active,
        'is_urgent': announcement.is_urgent,
        'publish_date': announcement.publish_date.strftime('%B %d, %Y at %I:%M %p'),
        'author': announcement.sender.get_full_name() if announcement.sender else 'Unknown'
    })

@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    try:
        user = User.query.get(user_id)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404

        db.session.delete(user)
        db.session.commit()
        return jsonify({'success': True, 'message': 'User deleted successfully'})
    except Exception as e:
        current_app.logger.error(f'Error deleting user {user_id}: {e}', exc_info=True)
        return jsonify({'success': False, 'error': 'Server error while deleting user'}), 500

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
    
    
@admin_bp.route('/complaints/<int:complaint_id>', methods=['GET'])
@login_required
def get_complaint_detail(complaint_id):
    complaint = Complaint.query.get(complaint_id)
    if not complaint:
        return jsonify({'error': 'Complaint not found'}), 404

    return jsonify({
        'id': complaint.id,
        'subject': complaint.subject,
        'body': complaint.body,
        'status': complaint.status,
        'reported_date': complaint.reported_date.strftime('%d/%m/%Y %I:%M %p'),
        'parent_name': complaint.parent.get_full_name() if complaint.parent else 'Unknown',
        'parent_id': complaint.parent_id
    })

def calculate_age(dob):
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

@admin_bp.route('/users/<int:user_id>/check-dependencies', methods=['GET'])
@login_required
def check_user_dependencies(user_id):
    try:
        if current_user.user_type != 'administrator':
            return jsonify({'error': 'Access denied'}), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found'}), 404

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
                'name': f"{user.first_name} {user.last_name}",
                'email': user.email,
                'user_type': user.user_type,
                'created_at': user.created_at.strftime('%Y-%m-%d'),
                'is_active': user.is_active
            },
            'can_delete': True,
            'dependencies': {}
        }

        # ✅ Parent: Children
        if user.user_type == 'parent':
            children = Child.query.filter_by(guardian_id=user.id).all()
            if children:
                dependencies['dependencies']['children'] = {
                    'count': len(children),
                    'items': [
                        {
                            'id': child.id,
                            'name': f"{child.first_name} {child.last_name}",
                            
                            'created_at': child.created_at.strftime('%Y-%m-%d')
                        } for child in children
                    ]
                }

        # ✅ Parent: Complaints
        complaints = Complaint.query.filter_by(parent_id=user.id).all()
        if complaints:
            dependencies['dependencies']['complaints'] = {
                'count': len(complaints),
                'pending': len([c for c in complaints if c.status == 'pending']),
                'resolved': len([c for c in complaints if c.status == 'resolved']),
                'items': [
                    {
                        'id': c.id,
                        'subject': c.subject,
                        'status': c.status,
                        'reported_date': c.reported_date.strftime('%Y-%m-%d')
                    } for c in complaints[:5]
                ]
            }

        # ✅ Teacher: Assessments
        if user.user_type == 'teacher':
            assessments = Assessment.query.filter_by(assessor_id=user.id).all()
            if assessments:
                dependencies['dependencies']['assessments'] = {
                    'count': len(assessments),
                    'items': [
                        {
                            'id': a.id,
                            'status': a.status,
                            'child_name': f"{a.child.first_name} {a.child.last_name}" if a.child else 'Unknown',
                            'created_at': a.created_at.strftime('%Y-%m-%d')
                        } for a in assessments[:5]
                    ]
                }

        return jsonify(dependencies)

    except Exception as e:
        current_app.logger.error("Dependency check failed", exc_info=True)
        return jsonify({'error': 'An error occurred while checking dependencies. Please try again.'}), 500
            
@admin_bp.route('/children/<int:child_id>')
@login_required
def view_child(child_id):
    """
    Admin view of a single child's detailed profile.
    """
    child = Child.query.get_or_404(child_id)
    guardian = User.query.get(child.guardian_id) if child.guardian_id else None
    return render_template('admin/view_child.html', child=child, guardian=guardian)
   

@admin_bp.route('/children/<int:child_id>/delete', methods=['POST'])
@login_required
def delete_child(child_id):
    """
    Admin deletes a child record (no dependencies assumed).
    """
    if current_user.user_type != 'administrator':
        flash("Access denied", "danger")
        return redirect(url_for('admin.children'))

    child = Child.query.get_or_404(child_id)

    try:
        db.session.delete(child)
        db.session.commit()
        flash(f"Child with ID {child_id} has been deleted successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Failed to delete child with ID {child_id}: {str(e)}", "danger")

    return redirect(url_for('admin.children'))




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
    # Get filter parameters
    search_query = request.args.get('search', '')
    gender_filter = request.args.get('gender', '')
    age_min = request.args.get('age_min', '')
    age_max = request.args.get('age_max', '')
    sort_by = request.args.get('sort_by', 'created_at')
    sort_order = request.args.get('sort_order', 'desc')
    
    # Base query
    query = Child.query
    
    # Apply filters
    if search_query:
        query = query.filter(
            db.or_(
                Child.first_name.ilike(f'%{search_query}%'),
                Child.last_name.ilike(f'%{search_query}%')
            )
        )
    
    if gender_filter:
        query = query.filter(Child.gender == gender_filter)
    
    # Apply sorting
    if sort_by == 'name':
        if sort_order == 'asc':
            query = query.order_by(Child.first_name.asc(), Child.last_name.asc())
        else:
            query = query.order_by(Child.first_name.desc(), Child.last_name.desc())
    elif sort_by == 'age':
        if sort_order == 'asc':
            query = query.order_by(Child.date_of_birth.desc())  # Younger first
        else:
            query = query.order_by(Child.date_of_birth.asc())   # Older first
    else:  # Default to created_at
        if sort_order == 'asc':
            query = query.order_by(Child.created_at.asc())
        else:
            query = query.order_by(Child.created_at.desc())
    
    children = query.all()
    
    # Apply age filtering after query (can't filter by calculated age in SQL)
    if age_min or age_max:
        filtered_children = []
        for child in children:
            age_months = child.get_age_in_months()
            if age_min and age_months < int(age_min):
                continue
            if age_max and age_months > int(age_max):
                continue
            filtered_children.append(child)
        children = filtered_children
    
    return render_template('admin/childrens.html', 
                          children=children,
                          filters={
                              'search': search_query,
                              'gender': gender_filter,
                              'age_min': age_min,
                              'age_max': age_max,
                              'sort_by': sort_by,
                              'sort_order': sort_order
                          })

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
@admin_bp.route('/reports/activities')
@login_required
def activities_report():
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    search_query = request.args.get('search_query')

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

    report_data = report_generator.get_activities_data(
        start_date=start_date_obj,
        end_date=end_date_obj,
        search_query=search_query
    )

    return render_template('admin/reports/activities.html', 
                         report_data=report_data,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date,
                             'search': search_query
                         })

@admin_bp.route('/reports/assessments')
@login_required
def assessments_report():
    if current_user.user_type != 'administrator':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    search_query = request.args.get('search')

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

    report_data = report_generator.get_assessments_data(
        start_date=start_date_obj,
        end_date=end_date_obj,
        search_query=search_query
    )

    return render_template('admin/reports/assessments.html', 
                         report_data=report_data,
                         filters={
                             'start_date': start_date,
                             'end_date': end_date,
                             'search': search_query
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
    if current_user.user_type != 'administrator':
        return jsonify({'error': 'Access denied'}), 403

    # Common filter inputs
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status')
    type_filter = request.args.get('type')
    user_type_filter = request.args.get('user_type')
    search_query = request.args.get('search')

    # Convert string dates to datetime objects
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

    # Get filtered data per report type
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

    elif report_type == 'activities':
        data = report_generator.get_activities_data(
            start_date=start_date_obj,
            end_date=end_date_obj,
            search_query=search_query
        )



    elif report_type == 'assessments':
        data = report_generator.get_assessments_data(
            start_date=start_date_obj,
            end_date=end_date_obj,
            search_query=search_query
        )

    else:
        return jsonify({'error': 'Invalid report type'}), 400

    # Filename & timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{report_type}_report_{timestamp}"

    # Export format: CSV
    if format == 'csv':
        content = report_generator.export_to_csv(data, filename, report_type)
        response = make_response(content)
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}.csv'
        return response

    # Export format: Excel
    elif format == 'xlsx':
        content = report_generator.export_to_excel(data, filename, report_type)
        response = make_response(content)
        response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}.xlsx'
        return response

    # Export format: PDF
    elif format == 'pdf':
        content = report_generator.export_to_pdf(data, report_type)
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