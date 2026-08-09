from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from forms import ChildForm

from datetime import datetime, timedelta
from models import db, Assessment, Child, Announcement, Complaint, User, SkillDomain, Activity, ActivityLog
from forms import ChildRegistrationForm
from utils.file_upload import save_uploaded_file
from utils.ml_integration import MLModelIntegration
from utils.ml_models.classifier import run_classification
import os
import random
from werkzeug.utils import secure_filename

teacher_bp = Blueprint('teacher', __name__)

# Initialize ML models
ml_models = MLModelIntegration()

@teacher_bp.route('/dashboard')
@login_required
def dashboard():
    """Teacher dashboard"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    recent_assessments = Assessment.query.filter_by(assessor_id=current_user.id).order_by(Assessment.created_at.desc()).limit(5).all()
    pending_complaints = Complaint.query.filter_by(status='pending').count()
    
    return render_template('teacher/teacher_dashboard.html', 
                         assessments=recent_assessments,
                         pending_complaints=pending_complaints)

@teacher_bp.route('/assessments')
@login_required
def assessments():
    """View all assessments created by teacher"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get all skill domains for the activity recommendation section
    skill_domains = SkillDomain.query.all()
    
    # Get all implemented activities by this teacher
    implemented_activities = db.session.query(
        ActivityLog, Activity, SkillDomain
    ).join(
        Activity, ActivityLog.activity_id == Activity.id
    ).join(
        SkillDomain, Activity.skill_domain_id == SkillDomain.id
    ).filter(
        ActivityLog.teacher_id == current_user.id
    ).order_by(
        ActivityLog.timestamp.desc()
    ).all()
    
    return render_template('teacher/assessments.html', 
                          implemented_activities=implemented_activities,
                          skill_domains=skill_domains)

@teacher_bp.route('/api/children_for_assessment', methods=['GET'])
@login_required
def children_for_assessment():
    """API endpoint to get children data for assessment grid"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    try:
        # Get all children with their basic information
        children = Child.query.all()
        
        # Format the data for the frontend
        children_data = []
        for child in children:
            children_data.append({
                'id': child.id,
                'first_name': child.first_name,
                'last_name': child.last_name,
                'full_name': child.get_full_name(),
                'age_years': child.get_age_in_years(),
                'age_months': child.get_age_in_months(),
                'gender': child.gender,
                'image': child.image
            })
        
        return jsonify({
            'success': True,
            'children': children_data
        })
        
    except Exception as e:
        return jsonify({'error': f'Failed to fetch children data: {str(e)}'}), 500

@teacher_bp.route('/api/submit_activity_assessment', methods=['POST'])
@login_required
def submit_activity_assessment():
    """API endpoint to submit assessment data for multiple children after an activity"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    try:
        data = request.json
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        activity_id = data.get('activity_id')
        activity_name = data.get('activity_name')
        skill_domain_id = data.get('skill_domain_id')
        skill_domain_name = data.get('skill_domain_name')
        assessment_date = data.get('assessment_date', datetime.utcnow().isoformat())
        children_assessments = data.get('children_assessments', [])
        
        if not activity_name or not skill_domain_name or not children_assessments:
            return jsonify({'error': 'Missing required data'}), 400
        
        # Parse assessment date
        try:
            assessment_date = datetime.fromisoformat(assessment_date)
        except (ValueError, TypeError):
            assessment_date = datetime.utcnow()
        
        # Process each child's assessment
        successful_assessments = []
        failed_assessments = []
        
        # Collect assessment data for ML analysis
        ml_assessment_data = []
        child_ids = []
        
        for child_assessment in children_assessments:
            child_id = child_assessment.get('child_id')
            participated = child_assessment.get('participated', False)
            
            # Skip children who didn't participate
            if not participated:
                continue
            
            # Get rating and remarks
            rating = child_assessment.get('rating')
            remarks = child_assessment.get('remarks', '')
            
            # Validate rating
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    failed_assessments.append({
                        'child_id': child_id,
                        'reason': 'Invalid rating (must be 1-5)'
                    })
                    continue
            except (ValueError, TypeError):
                failed_assessments.append({
                    'child_id': child_id,
                    'reason': 'Invalid rating format'
                })
                continue
            
            try:
                # Create assessment record
                assessment = Assessment(
                    child_id=child_id,
                    assessor_id=current_user.id,
                    title=f"{skill_domain_name} - {activity_name}",
                    description=f"Assessment for activity: {activity_name}",
                    assessment_type=skill_domain_name.lower(),
                    overall_score=rating,
                    observations=remarks,
                    status='completed',
                    completed_at=assessment_date
                )
                
                # Set domain-specific score based on skill domain
                domain_name = skill_domain_name.lower()
                if 'cognitive' in domain_name:
                    assessment.cognitive_score = rating
                elif 'language' in domain_name or 'communication' in domain_name:
                    assessment.language_score = rating
                elif 'motor' in domain_name or 'physical' in domain_name:
                    assessment.motor_score = rating
                elif 'social' in domain_name or 'emotional' in domain_name:
                    assessment.social_emotional_score = rating
                
                db.session.add(assessment)
                successful_assessments.append({
                    'child_id': child_id,
                    'assessment_id': None  # Will be updated after commit
                })
                
                # Add to ML assessment data
                ml_assessment_data.append({
                    'overall_score': assessment.overall_score,
                    'cognitive_score': assessment.cognitive_score or assessment.overall_score,
                    'language_score': assessment.language_score or assessment.overall_score,
                    'motor_score': assessment.motor_score or assessment.overall_score,
                    'social_emotional_score': assessment.social_emotional_score or assessment.overall_score,
                    'observations': 0 if not remarks else 1  # Simple encoding for now
                })
                child_ids.append(child_id)
                
            except Exception as e:
                failed_assessments.append({
                    'child_id': child_id,
                    'reason': str(e)
                })
        
        # Commit all successful assessments
        try:
            db.session.commit()
            
            # Update assessment IDs in the response
            for i, assessment in enumerate(db.session.new):
                if isinstance(assessment, Assessment) and i < len(successful_assessments):
                    successful_assessments[i]['assessment_id'] = assessment.id
            
            # Update the ActivityLog entry to mark assessment as recorded
            activity_log = ActivityLog.query.filter_by(
                teacher_id=current_user.id,
                activity_id=activity_id
            ).order_by(ActivityLog.timestamp.desc()).first()
            
            if activity_log:
                activity_log.assessment_status = 'recorded'
                activity_log.assessment_date = assessment_date
                db.session.commit()
            
            # Run ML analysis if we have assessment data
            if ml_assessment_data:
                try:
                    # Perform comprehensive analysis
                    analysis_results = ml_models.comprehensive_analysis(ml_assessment_data, child_ids)
                    
                    # Log insights for each child
                    for _, row in analysis_results.iterrows():
                        child_id = row['child_id']
                        classification = row['classification']
                        needs_intervention = row['needs_intervention']
                        weakest_skill = row['weakest_skill']
                        
                        # Find the corresponding assessment
                        assessment = next((a for a in successful_assessments if a['child_id'] == child_id), None)
                        if assessment:
                            assessment_obj = Assessment.query.get(assessment['assessment_id'])
                            if assessment_obj:
                                # Update assessment with ML insights
                                assessment_obj.recommendations = f"Classification: {classification.upper()}\n"
                                if needs_intervention:
                                    assessment_obj.recommendations += "⚠️ EARLY INTERVENTION ALERT: This child may need special attention\n"
                                assessment_obj.recommendations += f"Weakest skill area: {weakest_skill}\n"
                                assessment_obj.recommendations += row['insights']
                                db.session.commit()
                    
                except Exception as e:
                    print(f"ML analysis error: {str(e)}")
                    # Continue even if ML analysis fails
            
        except Exception as e:
            db.session.rollback()
            return jsonify({
                'success': False,
                'error': f'Failed to save assessments: {str(e)}'
            }), 500
        
        return jsonify({
            'success': True,
            'message': f'Successfully created {len(successful_assessments)} assessments',
            'successful_assessments': successful_assessments,
            'failed_assessments': failed_assessments
        })
        
    except Exception as e:
        return jsonify({'error': f'Failed to process assessment data: {str(e)}'}), 500

@teacher_bp.route('/api/recommend_activity', methods=['POST'])
@login_required
def recommend_activity():
    """API endpoint to recommend an activity based on skill domain"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    # Get parameters from request
    skill_domain_id = request.json.get('skill_domain_id')
    exclude_activity_id = request.json.get('exclude_activity_id')
    
    if not skill_domain_id:
        return jsonify({'error': 'Skill domain ID is required'}), 400
    
    try:
        # Convert skill_domain_id to integer
        skill_domain_id = int(skill_domain_id)
        
        # Get activities for the selected skill domain
        activities_query = Activity.query.filter_by(skill_domain_id=skill_domain_id)
        
        # Exclude specific activity if provided
        if exclude_activity_id:
            # Convert exclude_activity_id to integer
            exclude_activity_id = int(exclude_activity_id)
            activities_query = activities_query.filter(Activity.id != exclude_activity_id)
        
        # Get activities that haven't been suggested or implemented in the last 3 days
        three_days_ago = datetime.utcnow() - timedelta(days=3)
        recent_activity_ids = db.session.query(ActivityLog.activity_id).filter(
            ActivityLog.teacher_id == current_user.id,
            ActivityLog.timestamp >= three_days_ago
        ).all()
        
        recent_activity_ids = [id[0] for id in recent_activity_ids]
        
        if recent_activity_ids:
            activities_query = activities_query.filter(~Activity.id.in_(recent_activity_ids))
        
        # Get all eligible activities
        eligible_activities = activities_query.all()
        
        if not eligible_activities:
            # If no eligible activities, get all activities for the domain (ignoring the 3-day rule)
            activities_query = Activity.query.filter_by(skill_domain_id=skill_domain_id)
            
            # Still exclude the specific activity if provided
            if exclude_activity_id:
                activities_query = activities_query.filter(Activity.id != exclude_activity_id)
                
            eligible_activities = activities_query.all()
            
            if not eligible_activities:
                return jsonify({'error': 'No activities found for this skill domain'}), 404
        
        # Select a random activity
        selected_activity = random.choice(eligible_activities)
        
        # Log the activity suggestion
        activity_log = ActivityLog(
            teacher_id=current_user.id,
            activity_id=selected_activity.id,
            timestamp=datetime.utcnow()
        )
        
        db.session.add(activity_log)
        db.session.commit()
        
        # Return the activity details
        return jsonify({
            'success': True,
            'activity': selected_activity.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to recommend activity: {str(e)}'}), 500

@teacher_bp.route('/api/log_activity_implemented', methods=['POST'])
@login_required
def log_activity_implemented():
    """API endpoint to log when an activity is implemented"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    activity_id = request.json.get('activity_id')
    
    if not activity_id:
        return jsonify({'error': 'Activity ID is required'}), 400
    
    try:
        # Convert activity_id to integer
        activity_id = int(activity_id)
        
        # Get the activity
        activity = Activity.query.get(activity_id)
        if not activity:
            return jsonify({'error': 'Activity not found'}), 404
        
        # Increment implementation count
        activity.increment_implementation_count()
        
        # Log the activity implementation with assessment_status set to 'pending'
        activity_log = ActivityLog(
            teacher_id=current_user.id,
            activity_id=activity_id,
            timestamp=datetime.utcnow(),
            assessment_status='pending'
        )
        
        db.session.add(activity_log)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Activity marked as implemented successfully',
            'activity': activity.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to log activity implementation: {str(e)}'}), 500

@teacher_bp.route('/assessments/new', methods=['GET', 'POST'])
@login_required
def new_assessment():
    """Create new assessment"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        assessment = Assessment(
            child_id=request.form.get('child_id'),
            assessor_id=current_user.id,
            title=request.form.get('title'),
            description=request.form.get('description'),
            assessment_type=request.form.get('assessment_type'),
            overall_score=request.form.get('overall_score'),
            cognitive_score=request.form.get('cognitive_score'),
            language_score=request.form.get('language_score'),
            motor_score=request.form.get('motor_score'),
            social_emotional_score=request.form.get('social_emotional_score'),
            observations=request.form.get('observations'),
            recommendations=request.form.get('recommendations'),
            status=request.form.get('status', 'draft')
        )
        
        if assessment.status == 'completed':
            assessment.completed_at = datetime.utcnow()
        
        db.session.add(assessment)
        db.session.commit()
        
        # Run ML analysis on the new assessment
        try:
            assessment_data = [{
                'overall_score': float(assessment.overall_score) if assessment.overall_score else 0,
                'cognitive_score': float(assessment.cognitive_score) if assessment.cognitive_score else 0,
                'language_score': float(assessment.language_score) if assessment.language_score else 0,
                'motor_score': float(assessment.motor_score) if assessment.motor_score else 0,
                'social_emotional_score': float(assessment.social_emotional_score) if assessment.social_emotional_score else 0,
                'observations': 1 if assessment.observations else 0
            }]
            
            # Perform comprehensive analysis
            analysis_results = ml_models.comprehensive_analysis(assessment_data, [assessment.child_id])
            
            if not analysis_results.empty:
                row = analysis_results.iloc[0]
                
                # Update assessment with ML insights
                assessment.recommendations = f"Classification: {row['classification'].upper()}\n"
                if row['needs_intervention']:
                    assessment.recommendations += "⚠️ EARLY INTERVENTION ALERT: This child may need special attention\n"
                assessment.recommendations += f"Weakest skill area: {row['weakest_skill']}\n"
                assessment.recommendations += row['insights']
                db.session.commit()
        
        except Exception as e:
            print(f"ML analysis error: {str(e)}")
            # Continue even if ML analysis fails
        
        flash('Assessment created successfully', 'success')
        return redirect(url_for('teacher.assessments'))
    
    # Get all children for the dropdown
    children = Child.query.all()
    return render_template('teacher/new_assessment.html', children=children)

@teacher_bp.route('/assessments/<int:assessment_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_assessment(assessment_id):
    """Edit existing assessment"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    assessment = Assessment.query.filter_by(id=assessment_id, assessor_id=current_user.id).first_or_404()
    
    if request.method == 'POST':
        assessment.title = request.form.get('title')
        assessment.description = request.form.get('description')
        assessment.assessment_type = request.form.get('assessment_type')
        assessment.overall_score = request.form.get('overall_score')
        assessment.cognitive_score = request.form.get('cognitive_score')
        assessment.language_score = request.form.get('language_score')
        assessment.motor_score = request.form.get('motor_score')
        assessment.social_emotional_score = request.form.get('social_emotional_score')
        assessment.observations = request.form.get('observations')
        assessment.recommendations = request.form.get('recommendations')
        assessment.status = request.form.get('status')
        
        if assessment.status == 'completed' and not assessment.completed_at:
            assessment.completed_at = datetime.utcnow()
        
        db.session.commit()
        
        # Run ML analysis on the updated assessment
        try:
            assessment_data = [{
                'overall_score': float(assessment.overall_score) if assessment.overall_score else 0,
                'cognitive_score': float(assessment.cognitive_score) if assessment.cognitive_score else 0,
                'language_score': float(assessment.language_score) if assessment.language_score else 0,
                'motor_score': float(assessment.motor_score) if assessment.motor_score else 0,
                'social_emotional_score': float(assessment.social_emotional_score) if assessment.social_emotional_score else 0,
                'observations': 1 if assessment.observations else 0
            }]
            
            # Perform comprehensive analysis
            analysis_results = ml_models.comprehensive_analysis(assessment_data, [assessment.child_id])
            
            if not analysis_results.empty:
                row = analysis_results.iloc[0]
                
                # Update assessment with ML insights if recommendations field is empty or user requests update
                if not assessment.recommendations or request.form.get('update_recommendations'):
                    assessment.recommendations = f"Classification: {row['classification'].upper()}\n"
                    if row['needs_intervention']:
                        assessment.recommendations += "⚠️ EARLY INTERVENTION ALERT: This child may need special attention\n"
                    assessment.recommendations += f"Weakest skill area: {row['weakest_skill']}\n"
                    assessment.recommendations += row['insights']
                    db.session.commit()
        
        except Exception as e:
            print(f"ML analysis error: {str(e)}")
            # Continue even if ML analysis fails
        
        flash('Assessment updated successfully', 'success')
        return redirect(url_for('teacher.assessments'))
    
    children = Child.query.all()
    return render_template('teacher/edit_assessment.html', assessment=assessment, children=children)

@teacher_bp.route('/complaints')
@login_required
def complaints():
    """View and manage complaints"""
    if current_user.user_type != 'teacher':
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
    return render_template('teacher/complaints.html', complaints=complaints)

@teacher_bp.route('/complaints/<int:complaint_id>/respond', methods=['POST'])
@login_required
def respond_complaint(complaint_id):
    """Respond to a complaint"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    complaint = Complaint.query.get_or_404(complaint_id)
    
    complaint.resolution_notes = request.form.get('resolution_notes')
    complaint.resolved_by = current_user.id
    complaint.resolved_date = datetime.utcnow()
    complaint.status = 'resolved'
    
    db.session.commit()
    
    flash('Complaint resolved successfully', 'success')
    return redirect(url_for('teacher.complaints'))

@teacher_bp.route('/announcements')
@login_required
def announcements():
    """View teacher announcements with filtering"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    type_filter = request.args.get('type')
    search_query = request.args.get('search')
    scope = request.args.get('scope', 'my_announcements')
    
    # Base query for announcements
    if scope == 'all_announcements':
        query = Announcement.query
    else:
        query = Announcement.query.filter_by(sender_id=current_user.id)
    
    # Apply filters if provided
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
    
    if type_filter:
        query = query.filter(Announcement.announcement_type == type_filter)
    
    if search_query:
        search_pattern = f"%{search_query}%"
        query = query.filter(
            db.or_(
                Announcement.title.ilike(search_pattern),
                Announcement.content.ilike(search_pattern)
            )
        )
    
    # Order by date (newest first) by default
    announcements = query.order_by(Announcement.created_at.desc()).all()
    
    return render_template('teacher/announcements.html', 
                          announcements=announcements,
                          current_scope=scope)

@teacher_bp.route('/announcements/new', methods=['GET', 'POST'])
@login_required
def new_announcement():
    """Create new announcement"""
    if current_user.user_type != 'teacher':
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
        return redirect(url_for('teacher.announcements'))
    
    return render_template('teacher/new_announcement.html')

@teacher_bp.route('/announcements/<int:announcement_id>/toggle', methods=['POST'])
@login_required
def toggle_announcement(announcement_id):
    """Toggle announcement active status"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    announcement = Announcement.query.get_or_404(announcement_id)
    
    # Check if the current user is the creator of the announcement
    if announcement.sender_id != current_user.id:
        return jsonify({'error': 'You can only modify your own announcements'}), 403
    
    announcement.is_active = not announcement.is_active
    db.session.commit()
    
    status = 'published' if announcement.is_active else 'unpublished'
    return jsonify({'success': True, 'status': status})

@teacher_bp.route('/announcements/<int:announcement_id>/delete', methods=['POST'])
@login_required
def delete_announcement(announcement_id):
    """Delete an announcement"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403
    
    announcement = Announcement.query.get_or_404(announcement_id)
    
    # Check if the current user is the creator of the announcement
    if announcement.sender_id != current_user.id:
        return jsonify({'error': 'You can only delete your own announcements'}), 403
    
    try:
        db.session.delete(announcement)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Announcement deleted successfully'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Failed to delete announcement'}), 500

@teacher_bp.route('/children')
@login_required
def children():
    """View all children in the system"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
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
    
    return render_template('teacher/children.html', 
                          children=children,
                          filters={
                              'search': search_query,
                              'gender': gender_filter,
                              'age_min': age_min,
                              'age_max': age_max,
                              'sort_by': sort_by,
                              'sort_order': sort_order
                          })

@teacher_bp.route('/children/new', methods=['GET', 'POST'])
@login_required
def new_child():
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    form = ChildRegistrationForm()

    if form.validate_on_submit():
        try:
            guardian = User.query.filter_by(
                email=form.guardian_email.data.lower().strip(),
                user_type='parent'
            ).first()

            if not guardian:
                flash('Guardian not found. Please ensure the parent is registered.', 'error')
                return render_template('teacher/new_child.html', form=form)

            image_path = None
            if form.image.data:
                file_info = save_uploaded_file(form.image.data)
                if file_info:
                    image_path = file_info['filename']
                else:
                    flash('Failed to upload image. Please check file type and size.', 'warning')

            child = Child(
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                date_of_birth=form.date_of_birth.data,
                gender=form.gender.data,
                guardian_email=form.guardian_email.data.lower().strip(),
                guardian_id=guardian.id,
                image=image_path,
                notes=form.notes.data.strip() if form.notes.data else None
            )

            db.session.add(child)
            db.session.commit()

            flash(f'Child {child.get_full_name()} has been successfully registered!', 'success')
            return redirect(url_for('teacher.children'))

        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred while registering the child: {str(e)}', 'error')

    return render_template('teacher/new_child.html', form=form)



@teacher_bp.route('/children/<int:child_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_child(child_id):
    child = Child.query.get_or_404(child_id)
    form = ChildForm(obj=child)  # Prefill form

    if form.validate_on_submit():
        try:
            form.populate_obj(child)  # Update all fields

            db.session.commit()
            flash("Child profile updated successfully.", "success")
            return redirect(url_for('teacher.view_child', child_id=child.id))

        except Exception as e:
            db.session.rollback()
            flash(f"Error updating child: {str(e)}", "danger")

    return render_template('teacher/edit_child.html', form=form, child=child)

@teacher_bp.route('/children/<int:child_id>')
@login_required
def view_child(child_id):
    """View child details"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    child = Child.query.get_or_404(child_id)
    assessments = Assessment.query.filter_by(child_id=child_id).order_by(Assessment.created_at.desc()).all()
    
    # Get parent/guardian information
    guardian = User.query.get(child.guardian_id) if child.guardian_id else None
    
    # Run ML analysis on all assessments for this child
    try:
        assessment_data = []
        for assessment in assessments:
            assessment_data.append({
                'overall_score': float(assessment.overall_score) if assessment.overall_score else 0,
                'cognitive_score': float(assessment.cognitive_score) if assessment.cognitive_score else 0,
                'language_score': float(assessment.language_score) if assessment.language_score else 0,
                'motor_score': float(assessment.motor_score) if assessment.motor_score else 0,
                'social_emotional_score': float(assessment.social_emotional_score) if assessment.social_emotional_score else 0,
                'observations': 1 if assessment.observations else 0
            })
        
        if assessment_data:
            # Perform comprehensive analysis
            analysis_results = ml_models.comprehensive_analysis(assessment_data, [child.id] * len(assessment_data))
            
            # Get the most recent analysis (last row)
            if not analysis_results.empty:
                latest_analysis = analysis_results.iloc[-1]
                
                # Add ML insights to the template context
                ml_insights = {
                    'classification': latest_analysis['classification'],
                    'needs_intervention': latest_analysis['needs_intervention'],
                    'weakest_skill': latest_analysis['weakest_skill'],
                    'insights': latest_analysis['insights']
                }
                
                return render_template('teacher/view_child.html', 
                                      child=child, 
                                      assessments=assessments,
                                      guardian=guardian,
                                      ml_insights=ml_insights)
    
    except Exception as e:
        print(f"ML analysis error: {str(e)}")
        # Continue without ML insights if analysis fails
    
    return render_template('teacher/view_child.html', 
                          child=child, 
                          assessments=assessments,
                          guardian=guardian)

@teacher_bp.route('/activity_assessment')
@login_required
def activity_assessment():
    """Activity assessment grid interface"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))
    
    # Get activity ID and skill domain ID from query parameters if available
    activity_id = request.args.get('activity_id')
    activity_name = request.args.get('activity_name')
    skill_domain_id = request.args.get('skill_domain_id')
    skill_domain_name = request.args.get('skill_domain_name')
    
    return render_template('teacher/activity_assessment.html',
                          activity_id=activity_id,
                          activity_name=activity_name,
                          skill_domain_id=skill_domain_id,
                          skill_domain_name=skill_domain_name)

@teacher_bp.route('/ml-insights', methods=['GET'])
@login_required
def ml_insights():
    # from utils.ml_models.run_anomaly import detect_anomalies  # 👈 create this helper below

    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    # Get all children from DB
    children = Child.query.all()

    # Categorize by category field
    category_counts = {
        'good': 0,
        'medium': 0,
        'bad': 0,
        'flagged': 0
    }

    categorized_children = {
        'good': [],
        'medium': [],
        'bad': [],
        'flagged': [],
        'unknown': []
    }

    # Detect anomalies dynamically
    # flagged_ids = detect_anomalies(children)  # 👈 return list of child.id flagged

    for child in children:
        # if child.id in flagged_ids:
        #     category = 'flagged'
        if child.category == 1:
            category = 'good'
        elif child.category == 2:
            category = 'medium'
        elif child.category == 0:
            category = 'bad'
        else:
            category = 'unknown'

        category_counts[category] += 1
        categorized_children[category].append(child)

    return render_template('teacher/ml_insights.html',
                           category_counts=category_counts,
                           categorized_children=categorized_children)

@teacher_bp.route('/run-ml-classifier', methods=['POST'])
@login_required
def run_ml_classifier():
    """Run the ML classifier to update child categories"""
    if current_user.user_type != 'teacher':
        return jsonify({'error': 'Access denied'}), 403

    try:
        from utils.ml_models.classifier import run_classification

        print("🧠 Starting ML classification...")
        result = run_classification()
        print("✅ Classification result:", result)

        if result.get('success'):
            return jsonify({'success': True, 'message': result['message']})
        else:
            return jsonify({'success': False, 'error': result['message']}), 500

    except Exception as e:
        import traceback
        traceback.print_exc()  # 👈 Full traceback in console
        print(f"🔥 Error running ML classifier: {str(e)}")
        return jsonify({
            'success': False,
            'error': f'Failed to run classifier: {str(e)}'
        }), 500
@teacher_bp.route('/skill-gap-analysis', methods=['GET'])
@login_required
def skill_gap_analysis():
    from models import Child, Assessment

    children = Child.query.all()
    gap_results = []

    # Domain-specific support suggestions
    domain_suggestions = {
        'Cognitive': 'Use memory games, pattern puzzles, and logical activities.',
        'Language': 'Introduce rhymes, storytelling, object-naming games.',
        'Motor': 'Encourage fine motor skills with stacking, drawing, and bead threading.',
        'Social-Emotional': 'Use circle time, cooperative play, and empathy games.'
    }

    for child in children:
        assessments = Assessment.query.filter_by(child_id=child.id)\
                                      .filter(Assessment.status == 'completed').all()

        if not assessments:
            continue

        domain_totals = {
            'Cognitive': [],
            'Language': [],
            'Motor': [],
            'Social-Emotional': []
        }

        for a in assessments:
            if a.cognitive_score is not None:
                domain_totals['Cognitive'].append(a.cognitive_score)
            if a.language_score is not None:
                domain_totals['Language'].append(a.language_score)
            if a.motor_score is not None:
                domain_totals['Motor'].append(a.motor_score)
            if a.social_emotional_score is not None:
                domain_totals['Social-Emotional'].append(a.social_emotional_score)

        # Compute average scores
        avg_scores = {}
        for domain, scores in domain_totals.items():
            avg_scores[domain] = round(sum(scores) / len(scores), 2) if scores else None

        valid_scores = {d: s for d, s in avg_scores.items() if s is not None}
        if not valid_scores:
            continue

        weakest_domain = min(valid_scores, key=valid_scores.get)
        weakest_score = valid_scores[weakest_domain]
        suggestion = domain_suggestions.get(weakest_domain, "Consider targeted interventions.")

        gap_results.append({
            "child_id": child.id,
            "name": f"{child.first_name} {child.last_name}",
            "all_scores": avg_scores,
            "weakest_domain": weakest_domain,
            "weak_score": weakest_score,
            "suggestion": suggestion
        })

    return render_template("teacher/skill_gap.html", gap_results=gap_results)


    return render_template('teacher/skill_gap.html', gap_results=gap_results)
@teacher_bp.route('/flagged-children', methods=['GET'])
@login_required
def flagged_children():
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    children = Child.query.all()

    from utils.ml_models.run_anomaly import detect_anomalies
    flagged_info = detect_anomalies(children)

    flagged_list = []
    for child in children:
        if child.id in flagged_info:
            flagged_list.append({
                "child": child,
                "summary": flagged_info[child.id]['summary'],
                "overall_scores": flagged_info[child.id]['overall_scores'],
                "insights": flagged_info[child.id]['insights']
            })

    return render_template('teacher/flagged_children.html', flagged_children=flagged_list)
@teacher_bp.route('/skill_domains')
@login_required
def skill_domains():
    """Show all skill domains and their activities"""
    if current_user.user_type != 'teacher':
        flash('Access denied', 'error')
        return redirect(url_for('main.index'))

    skill_domains = SkillDomain.query.order_by(SkillDomain.id.asc()).all()
    return render_template('teacher/skill_domains.html', skill_domains=skill_domains)