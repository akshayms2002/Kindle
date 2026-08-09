import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
from models import Activity, ActivityLog, Assessment, SkillDomain, db, User, Child, Complaint, Announcement
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.lib.colors import HexColor
import io
import csv
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, PieChart, Reference
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
import base64

class ReportGenerator:
    """Main class for generating administrative reports"""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=18,
            spaceAfter=30,
            textColor=colors.HexColor('#1f2937')
        )
        self.heading_style = ParagraphStyle(
            'CustomHeading',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=12,
            textColor=colors.HexColor('#4f46e5')
        )
    def get_activities_data(self, start_date=None, end_date=None, search_query=None):
    # Filter activities by search query
        activities_query = Activity.query
        if search_query:
            activities_query = activities_query.filter(Activity.activity_name.ilike(f"%{search_query}%"))
        activities = activities_query.all()

        # Compute activity usage
        total_activities = len(activities)
        activity_usage = {a.activity_name: a.implementation_count for a in activities}
        top_activities = sorted(activities, key=lambda a: a.implementation_count, reverse=True)[:10]

        # Filter logs based on filtered activities
        logs_query = db.session.query(
            ActivityLog.id,
            ActivityLog.timestamp,
            ActivityLog.teacher_id,
            Activity.id.label("activity_id"),
            Activity.activity_name,
            Activity.implementation_count,
            SkillDomain.name.label("skill_domain_name")
        ).join(Activity, ActivityLog.activity_id == Activity.id
        ).join(SkillDomain, Activity.skill_domain_id == SkillDomain.id)

        # Apply filters
        if search_query:
            logs_query = logs_query.filter(Activity.activity_name.ilike(f"%{search_query}%"))
        if start_date:
            logs_query = logs_query.filter(ActivityLog.timestamp >= start_date)
        if end_date:
            logs_query = logs_query.filter(ActivityLog.timestamp <= end_date)

        logs = logs_query.order_by(ActivityLog.timestamp.desc()).all()  # <-- descending

        return {
            'total_activities': total_activities,
            'activity_usage': activity_usage,
            'top_activities': top_activities,
            'logs': logs,
            'activities_list': activities
        }


    def get_assessments_data(self, start_date=None, end_date=None, search_query=None, domain_filter=None, child_id=None):
        query = Assessment.query

        if start_date:
            query = query.filter(Assessment.date >= start_date)
        if end_date:
            query = query.filter(Assessment.date <= end_date)
        if search_query:
            query = query.filter(Assessment.domain.ilike(f'%{search_query}%'))
        if domain_filter:
            query = query.filter(Assessment.domain == domain_filter)
        if child_id:
            query = query.filter(Assessment.child_id == child_id)

        assessments = query.all()
        total_assessments = len(assessments)

        domain_scores = {}
        for a in assessments:
            domain_scores.setdefault(a.domain, []).append(a.score)
        domain_averages = {k: round(sum(v)/len(v), 2) for k, v in domain_scores.items()}

        return {
            'total_assessments': total_assessments,
            'domain_averages': domain_averages,
            'assessments_list': assessments
        }


    def get_complaints_data(self, start_date=None, end_date=None, status_filter=None, search_query=None):
        """Generate complaints report data"""
        query = Complaint.query.join(User, Complaint.parent_id == User.id)
        
        # Apply filters
        if start_date:
            query = query.filter(Complaint.reported_date >= start_date)
        if end_date:
            query = query.filter(Complaint.reported_date <= end_date)
        if status_filter:
            query = query.filter(Complaint.status == status_filter)
        if search_query:
            query = query.filter(
                or_(
                    Complaint.subject.ilike(f'%{search_query}%'),
                    Complaint.body.ilike(f'%{search_query}%')
                )
            )
        
        complaints = query.all()
        
        # Calculate metrics
        total_complaints = len(complaints)
        status_breakdown = {}
        for status in ['pending', 'resolved', 'deleted']:
            status_breakdown[status] = len([c for c in complaints if c.status == status])
        
        # Calculate average resolution time
        resolved_complaints = [c for c in complaints if c.status == 'resolved' and c.resolved_date]
        avg_resolution_time = 0
        if resolved_complaints:
            total_days = sum([(c.resolved_date - c.reported_date).days for c in resolved_complaints])
            avg_resolution_time = total_days / len(resolved_complaints)
        
        # Most common issues (based on subject keywords)
        subject_words = {}
        for complaint in complaints:
            words = complaint.subject.lower().split()
            for word in words:
                if len(word) > 3:  # Only count meaningful words
                    subject_words[word] = subject_words.get(word, 0) + 1
        
        common_issues = sorted(subject_words.items(), key=lambda x: x[1], reverse=True)[:10]
        
        # Monthly trend data
        monthly_data = {}
        for complaint in complaints:
            month_key = complaint.reported_date.strftime('%Y-%m')
            monthly_data[month_key] = monthly_data.get(month_key, 0) + 1
        
        return {
            'total_complaints': total_complaints,
            'status_breakdown': status_breakdown,
            'avg_resolution_time': round(avg_resolution_time, 1),
            'common_issues': common_issues,
            'monthly_trend': monthly_data,
            'complaints_list': complaints,
            'resolution_rate': round((status_breakdown['resolved'] / total_complaints * 100), 1) if total_complaints > 0 else 0
        }

    def get_announcements_data(self, start_date=None, end_date=None, type_filter=None, search_query=None):
        """Generate announcements analytics data"""
        query = Announcement.query.join(User, Announcement.sender_id == User.id)
        
        # Apply filters
        if start_date:
            query = query.filter(Announcement.publish_date >= start_date)
        if end_date:
            query = query.filter(Announcement.publish_date <= end_date)
        if type_filter:
            query = query.filter(Announcement.announcement_type == type_filter)
        if search_query:
            query = query.filter(
                or_(
                    Announcement.title.ilike(f'%{search_query}%'),
                    Announcement.content.ilike(f'%{search_query}%')
                )
            )
        
        announcements = query.all()
        
        # Calculate metrics
        total_announcements = len(announcements)
        type_breakdown = {}
        for ann_type in ['general', 'event', 'emergency']:
            type_breakdown[ann_type] = len([a for a in announcements if a.announcement_type == ann_type])
        
        # Status breakdown
        status_breakdown = {
            'published': len([a for a in announcements if a.is_active]),
            'draft': len([a for a in announcements if not a.is_active])
        }
        
        # Urgent announcements
        urgent_count = len([a for a in announcements if a.is_urgent])
        
        # Monthly trend
        monthly_data = {}
        for announcement in announcements:
            month_key = announcement.publish_date.strftime('%Y-%m')
            monthly_data[month_key] = monthly_data.get(month_key, 0) + 1
        
        # Sender breakdown
        sender_breakdown = {}
        for announcement in announcements:
            sender_type = announcement.sender.user_type if announcement.sender else 'unknown'
            sender_breakdown[sender_type] = sender_breakdown.get(sender_type, 0) + 1
        
        return {
            'total_announcements': total_announcements,
            'type_breakdown': type_breakdown,
            'status_breakdown': status_breakdown,
            'urgent_count': urgent_count,
            'monthly_trend': monthly_data,
            'sender_breakdown': sender_breakdown,
            'announcements_list': announcements,
            'publish_rate': round((status_breakdown['published'] / total_announcements * 100), 1) if total_announcements > 0 else 0
        }

    def get_users_data(self, start_date=None, end_date=None, user_type_filter=None, status_filter=None):
        """Generate user activity report data"""
        query = User.query
        
        # Apply filters
        if start_date:
            query = query.filter(User.created_at >= start_date)
        if end_date:
            query = query.filter(User.created_at <= end_date)
        if user_type_filter:
            query = query.filter(User.user_type == user_type_filter)
        if status_filter == 'active':
            query = query.filter(User.is_active == True)
        elif status_filter == 'inactive':
            query = query.filter(User.is_active == False)
        
        users = query.all()
        
        # Calculate metrics
        total_users = len(users)
        active_users = len([u for u in users if u.is_active])
        
        # User type breakdown
        type_breakdown = {}
        for user_type in ['parent', 'teacher', 'administrator']:
            type_breakdown[user_type] = len([u for u in users if u.user_type == user_type])
        
        # Registration trend (monthly)
        monthly_registrations = {}
        for user in users:
            month_key = user.created_at.strftime('%Y-%m')
            monthly_registrations[month_key] = monthly_registrations.get(month_key, 0) + 1
        
        # Login activity (users with recent login)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        recent_logins = len([u for u in users if u.last_login and u.last_login >= thirty_days_ago])
        
        return {
            'total_users': total_users,
            'active_users': active_users,
            'inactive_users': total_users - active_users,
            'type_breakdown': type_breakdown,
            'monthly_registrations': monthly_registrations,
            'recent_logins': recent_logins,
            'users_list': users,
            'activity_rate': round((recent_logins / total_users * 100), 1) if total_users > 0 else 0
        }


    def generate_chart_base64(self, data, chart_type='bar', title='Chart'):
        """Generate a base64 encoded chart image"""
        plt.figure(figsize=(10, 6))
        plt.style.use('seaborn-v0_8')
        
        if chart_type == 'bar':
            keys = list(data.keys())
            values = list(data.values())
            plt.bar(keys, values, color='#4f46e5')
            plt.xticks(rotation=45)
        elif chart_type == 'pie':
            keys = list(data.keys())
            values = list(data.values())
            plt.pie(values, labels=keys, autopct='%1.1f%%', startangle=90)
        elif chart_type == 'line':
            keys = list(data.keys())
            values = list(data.values())
            plt.plot(keys, values, marker='o', color='#4f46e5')
            plt.xticks(rotation=45)
        
        plt.title(title, fontsize=14, fontweight='bold')
        plt.tight_layout()
        
        # Convert to base64
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=150, bbox_inches='tight')
        buffer.seek(0)
        image_base64 = base64.b64encode(buffer.getvalue()).decode()
        plt.close()
        
        return image_base64

    def export_to_csv(self, data, filename, report_type):
        """Export report data to CSV format"""
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow([f'{report_type.title()} Report'])
        writer.writerow([f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'])
        writer.writerow([])  # Empty row
        
        if report_type == 'complaints':
            writer.writerow(['Summary'])
            writer.writerow(['Total Complaints', data['total_complaints']])
            writer.writerow(['Pending', data['status_breakdown']['pending']])
            writer.writerow(['Resolved', data['status_breakdown']['resolved']])
            writer.writerow(['Deleted', data['status_breakdown']['deleted']])
            writer.writerow(['Average Resolution Time (days)', data['avg_resolution_time']])
            writer.writerow(['Resolution Rate (%)', data['resolution_rate']])
            writer.writerow([])
            
            writer.writerow(['Detailed Complaints'])
            writer.writerow(['ID', 'Subject', 'Status', 'Reported Date', 'Parent Name'])
            for complaint in data['complaints_list']:
                writer.writerow([
                    complaint.id,
                    complaint.subject,
                    complaint.status,
                    complaint.reported_date.strftime('%Y-%m-%d'),
                    complaint.parent.get_full_name() if complaint.parent else 'Unknown'
                ])
        
        elif report_type == 'announcements':
            writer.writerow(['Summary'])
            writer.writerow(['Total Announcements', data['total_announcements']])
            writer.writerow(['Published', data['status_breakdown']['published']])
            writer.writerow(['Draft', data['status_breakdown']['draft']])
            writer.writerow(['Urgent', data['urgent_count']])
            writer.writerow(['Publish Rate (%)', data['publish_rate']])
            writer.writerow([])
            
            writer.writerow(['Detailed Announcements'])
            writer.writerow(['ID', 'Title', 'Type', 'Status', 'Urgent', 'Published Date', 'Sender'])
            for announcement in data['announcements_list']:
                writer.writerow([
                    announcement.id,
                    announcement.title,
                    announcement.announcement_type,
                    'Published' if announcement.is_active else 'Draft',
                    'Yes' if announcement.is_urgent else 'No',
                    announcement.publish_date.strftime('%Y-%m-%d'),
                    announcement.sender.get_full_name() if announcement.sender else 'Unknown'
                ])
        
        elif report_type == 'users':
            writer.writerow(['Summary'])
            writer.writerow(['Total Users', data['total_users']])
            writer.writerow(['Active Users', data['active_users']])
            writer.writerow(['Inactive Users', data['inactive_users']])
            writer.writerow(['Recent Logins (30 days)', data['recent_logins']])
            writer.writerow(['Activity Rate (%)', data['activity_rate']])
            writer.writerow([])
            
            writer.writerow(['Detailed Users'])
            writer.writerow(['ID', 'Name', 'Email', 'Type', 'Status', 'Created Date', 'Last Login'])
            for user in data['users_list']:
                writer.writerow([
                    user.id,
                    user.get_full_name(),
                    user.email,
                    user.user_type,
                    'Active' if user.is_active else 'Inactive',
                    user.created_at.strftime('%Y-%m-%d'),
                    user.last_login.strftime('%Y-%m-%d') if user.last_login else 'Never'
                ])
        elif report_type == 'activities':
            writer.writerow(['Summary'])
            writer.writerow(['Total Activities', data['total_activities']])
            writer.writerow([])
            writer.writerow(['Detailed Activities'])
            writer.writerow(['ID', 'Name', 'Implementation Count'])
            for a in data['activities_list']:
                writer.writerow([a.id, a.activity_name, a.implementation_count])
            writer.writerow([])
            writer.writerow(['Recent Logs'])
            writer.writerow(['Log ID', 'Activity ID', 'Activity Name', 'Skill Domain', 'Teacher ID', 'Timestamp'])
            for log in data['logs']:
                writer.writerow([log.id, log.activity_id, log.activity_name, log.skill_domain_name, log.teacher_id, log.timestamp.strftime('%Y-%m-%d %H:%M')])

        elif report_type == 'assessments':
            writer.writerow(['Summary'])
            writer.writerow(['Total Assessments', data['total_assessments']])
            writer.writerow([])
            writer.writerow(['Domain Averages'])
            writer.writerow(['Domain', 'Average Score'])
            for domain, avg in data['domain_averages'].items():
                writer.writerow([domain, avg])
            writer.writerow([])
            writer.writerow(['Detailed Assessments'])
            writer.writerow(['ID', 'Child ID', 'Domain', 'Score', 'Date'])
            for a in data['assessments_list']:
                writer.writerow([a.id, a.child_id, a.domain, a.score, a.date.strftime('%Y-%m-%d')])
    
        
        output.seek(0)
        return output.getvalue()

    def export_to_excel(self, data, filename, report_type):
        """Export report data to Excel format"""
        wb = Workbook()
        ws = wb.active
        ws.title = f"{report_type.title()} Report"
        
        # Styling
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
        title_font = Font(bold=True, size=16)
        
        # Title
        ws['A1'] = f'{report_type.title()} Report'
        ws['A1'].font = title_font
        ws['A2'] = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
        
        row = 4
        
        if report_type == 'complaints':
            # Summary section
            ws[f'A{row}'] = 'Summary'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            
            summary_data = [
                ['Total Complaints', data['total_complaints']],
                ['Pending', data['status_breakdown']['pending']],
                ['Resolved', data['status_breakdown']['resolved']],
                ['Deleted', data['status_breakdown']['deleted']],
                ['Average Resolution Time (days)', data['avg_resolution_time']],
                ['Resolution Rate (%)', data['resolution_rate']]
            ]
            
            for item in summary_data:
                ws[f'A{row}'] = item[0]
                ws[f'B{row}'] = item[1]
                row += 1
            
            row += 2
            
            # Detailed data
            ws[f'A{row}'] = 'Detailed Complaints'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            
            headers = ['ID', 'Subject', 'Status', 'Reported Date', 'Parent Name']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
            row += 1
            
            for complaint in data['complaints_list']:
                ws[f'A{row}'] = complaint.id
                ws[f'B{row}'] = complaint.subject
                ws[f'C{row}'] = complaint.status
                ws[f'D{row}'] = complaint.reported_date.strftime('%Y-%m-%d')
                ws[f'E{row}'] = complaint.parent.get_full_name() if complaint.parent else 'Unknown'
                row += 1

        elif report_type == 'announcements':
            # Summary section
            ws[f'A{row}'] = 'Summary'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1

            summary_data = [
                ['Total Announcements', data['total_announcements']],
                ['Published', data['status_breakdown']['published']],
                ['Draft', data['status_breakdown']['draft']],
                ['Urgent', data['urgent_count']],
                ['Publish Rate (%)', data['publish_rate']]
            ]

            for item in summary_data:
                ws[f'A{row}'] = item[0]
                ws[f'B{row}'] = item[1]
                row += 1

            row += 2

            # Detailed data
            ws[f'A{row}'] = 'Detailed Announcements'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1

            headers = ['ID', 'Title', 'Type', 'Status', 'Urgent', 'Published Date', 'Sender']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
            row += 1

            for ann in data['announcements_list']:
                ws[f'A{row}'] = ann.id
                ws[f'B{row}'] = ann.title
                ws[f'C{row}'] = ann.announcement_type
                ws[f'D{row}'] = 'Published' if ann.is_active else 'Draft'
                ws[f'E{row}'] = 'Yes' if ann.is_urgent else 'No'
                ws[f'F{row}'] = ann.publish_date.strftime('%Y-%m-%d') if ann.publish_date else 'N/A'
                ws[f'G{row}'] = ann.sender.get_full_name() if ann.sender else 'Unknown'
                row += 1
                
        elif report_type == 'users':
            # Summary section
            ws[f'A{row}'] = 'Summary'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1

            summary_data = [
                ['Total Users', data['total_users']],
                ['Active Users', data['active_users']],
                ['Inactive Users', data['inactive_users']],
                ['Recent Logins (30 days)', data['recent_logins']],
                ['Activity Rate (%)', data['activity_rate']]
            ]

            for item in summary_data:
                ws[f'A{row}'] = item[0]
                ws[f'B{row}'] = item[1]
                row += 1

            row += 2

            # Detailed data
            ws[f'A{row}'] = 'Detailed Users'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1

            headers = ['ID', 'Name', 'Email', 'Type', 'Status', 'Created Date', 'Last Login']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center")
            row += 1

            for user in data['users_list']:
                ws[f'A{row}'] = user.id
                ws[f'B{row}'] = user.get_full_name()
                ws[f'C{row}'] = user.email
                ws[f'D{row}'] = user.user_type
                ws[f'E{row}'] = 'Active' if user.is_active else 'Inactive'
                ws[f'F{row}'] = user.created_at.strftime('%Y-%m-%d')
                ws[f'G{row}'] = user.last_login.strftime('%Y-%m-%d') if user.last_login else 'Never'
                row += 1
        elif report_type == 'activities':
            ws[f'A{row}'] = 'Summary'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            ws[f'A{row}'] = 'Total Activities'
            ws[f'B{row}'] = data['total_activities']
            row += 2
            ws[f'A{row}'] = 'Detailed Activities'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            headers = ['ID', 'Name', 'Implementation Count']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
            row += 1
            for a in data['activities_list']:
                ws[f'A{row}'] = a.id
                ws[f'B{row}'] = a.activity_name
                ws[f'C{row}'] = a.implementation_count
                row += 1
            row += 2
            ws[f'A{row}'] = 'Recent Logs'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            headers = ['Log ID', 'Activity ID', 'Activity Name', 'Skill Domain', 'Teacher ID', 'Timestamp']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
            row += 1
            for log in data['logs']:
                ws[f'A{row}'] = log.id
                ws[f'B{row}'] = log.activity_id
                ws[f'C{row}'] = log.activity_name
                ws[f'D{row}'] = log.skill_domain_name
                ws[f'E{row}'] = log.teacher_id
                ws[f'F{row}'] = log.timestamp.strftime('%Y-%m-%d %H:%M')
                row += 1

        elif report_type == 'assessments':
            ws[f'A{row}'] = 'Summary'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            ws[f'A{row}'] = 'Total Assessments'
            ws[f'B{row}'] = data['total_assessments']
            row += 2
            ws[f'A{row}'] = 'Domain Averages'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            ws[f'A{row}'] = 'Domain'
            ws[f'B{row}'] = 'Average Score'
            row += 1
            for domain, avg in data['domain_averages'].items():
                ws[f'A{row}'] = domain
                ws[f'B{row}'] = avg
                row += 1
            row += 1
            ws[f'A{row}'] = 'Detailed Assessments'
            ws[f'A{row}'].font = Font(bold=True)
            row += 1
            headers = ['ID', 'Child ID', 'Domain', 'Score', 'Date']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=row, column=col, value=header)
                cell.font = header_font
                cell.fill = header_fill
            row += 1
            for a in data['assessments_list']:
                ws[f'A{row}'] = a.id
                ws[f'B{row}'] = a.child_id
                ws[f'C{row}'] = a.domain
                ws[f'D{row}'] = a.score
                ws[f'E{row}'] = a.date.strftime('%Y-%m-%d')
                row += 1
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Save to BytesIO
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output.getvalue()

    def export_to_pdf(self, data, report_type):
        """Export report data to PDF format"""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        story = []

        # Title
        title = Paragraph(f'{report_type.title()} Report', self.title_style)
        story.append(title)

        # Generation date
        date_para = Paragraph(f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', self.styles['Normal'])
        story.append(date_para)
        story.append(Spacer(1, 20))

        if report_type == 'complaints':
            # Executive Summary
            summary_heading = Paragraph('Executive Summary', self.heading_style)
            story.append(summary_heading)

            summary_text = f"""
            This report provides a comprehensive analysis of complaint management activities. 
            A total of {data['total_complaints']} complaints were analyzed, with a resolution rate of {data['resolution_rate']}%. 
            The average resolution time is {data['avg_resolution_time']} days.
            """
            story.append(Paragraph(summary_text, self.styles['Normal']))
            story.append(Spacer(1, 20))

            # Summary table
            summary_data = [
                ['Metric', 'Value'],
                ['Total Complaints', str(data['total_complaints'])],
                ['Pending', str(data['status_breakdown']['pending'])],
                ['Resolved', str(data['status_breakdown']['resolved'])],
                ['Deleted', str(data['status_breakdown']['deleted'])],
                ['Average Resolution Time (days)', str(data['avg_resolution_time'])],
                ['Resolution Rate (%)', str(data['resolution_rate'])]
            ]

            summary_table = Table(summary_data)
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(summary_table)
            story.append(Spacer(1, 20))

            # Detailed complaints table (first 20 records)
            details_heading = Paragraph('Detailed Complaints (Top 20)', self.heading_style)
            story.append(details_heading)

            details_data = [['ID', 'Subject', 'Status', 'Date', 'Parent']]
            for complaint in data['complaints_list'][:20]:
                details_data.append([
                    str(complaint.id),
                    complaint.subject[:30] + '...' if len(complaint.subject) > 30 else complaint.subject,
                    complaint.status,
                    complaint.reported_date.strftime('%Y-%m-%d'),
                    complaint.parent.get_full_name()[:20] if complaint.parent else 'Unknown'
                ])

            details_table = Table(details_data)
            details_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(details_table)

        elif report_type == 'announcements':
            summary_heading = Paragraph('Executive Summary', self.heading_style)
            story.append(summary_heading)

            summary_text = f"""
            This report analyzes {data['total_announcements']} announcements with a publish rate of {data['publish_rate']}%.
            """
            story.append(Paragraph(summary_text, self.styles['Normal']))
            story.append(Spacer(1, 20))

            summary_data = [
                ['Metric', 'Value'],
                ['Total Announcements', str(data['total_announcements'])],
                ['Published', str(data['status_breakdown']['published'])],
                ['Draft', str(data['status_breakdown']['draft'])],
                ['Urgent', str(data['urgent_count'])],
                ['Publish Rate (%)', str(data['publish_rate'])]
            ]

            summary_table = Table(summary_data)
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(summary_table)
            story.append(Spacer(1, 20))

            details_heading = Paragraph('Detailed Announcements (Top 20)', self.heading_style)
            story.append(details_heading)

            details_data = [['ID', 'Title', 'Type', 'Status', 'Urgent', 'Date', 'Sender']]
            for ann in data['announcements_list'][:20]:
                details_data.append([
                    str(ann.id),
                    ann.title[:25] + '...' if len(ann.title) > 25 else ann.title,
                    ann.announcement_type.title(),
                    'Published' if ann.is_active else 'Draft',
                    'Yes' if ann.is_urgent else 'No',
                    ann.publish_date.strftime('%Y-%m-%d') if ann.publish_date else 'N/A',
                    ann.sender.get_full_name() if ann.sender else 'Unknown'
                ])

            details_table = Table(details_data)
            details_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(details_table)
            
        elif report_type == 'users':
            summary_heading = Paragraph('Executive Summary', self.heading_style)
            story.append(summary_heading)
            summary_text = f"""
            This report summarizes user registrations, logins, and activity levels.
            Total users: {data['total_users']}, with an activity rate of {data['activity_rate']}%.
            """
            story.append(Paragraph(summary_text, self.styles['Normal']))
            story.append(Spacer(1, 20))

            summary_data = [
                ['Metric', 'Value'],
                ['Total Users', str(data['total_users'])],
                ['Active Users', str(data['active_users'])],
                ['Inactive Users', str(data['inactive_users'])],
                ['Recent Logins (30 days)', str(data['recent_logins'])],
                ['Activity Rate (%)', str(data['activity_rate'])]
            ]

            summary_table = Table(summary_data)
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(summary_table)
            story.append(Spacer(1, 20))

            details_heading = Paragraph('Detailed Users (Top 20)', self.heading_style)
            story.append(details_heading)

            details_data = [['ID', 'Name', 'Email', 'Type', 'Status', 'Created Date', 'Last Login']]
            for user in data['users_list'][:20]:
                details_data.append([
                    str(user.id),
                    user.get_full_name(),
                    user.email,
                    user.user_type,
                    'Active' if user.is_active else 'Inactive',
                    user.created_at.strftime('%Y-%m-%d'),
                    user.last_login.strftime('%Y-%m-%d') if user.last_login else 'Never'
                ])

            details_table = Table(details_data)
            details_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(details_table)

        elif report_type == 'activities':
            story.append(Paragraph("Summary", self.heading_style))
            summary_data = [["Total Activities", data['total_activities']]]
            story.append(Table(summary_data, hAlign='LEFT'))
            story.append(Spacer(1, 0.2 * inch))

            story.append(Paragraph("Detailed Activities", self.heading_style))
            activity_table_data = [["ID", "Name", "Implementation Count"]] + [[a.id, a.activity_name, a.implementation_count] for a in data['activities_list']]
            table = Table(activity_table_data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(table)
            story.append(PageBreak())

            story.append(Paragraph("Recent Logs", self.heading_style))
            logs_table_data = [["Log ID", "Activity ID", "Activity Name", "Skill Domain", "Teacher ID", "Timestamp"]] + [
                [log.id, log.activity_id, log.activity_name, log.skill_domain_name, log.teacher_id, log.timestamp.strftime('%Y-%m-%d %H:%M')] for log in data['logs']
            ]
            logs_table = Table(logs_table_data)
            logs_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey)
            ]))
            story.append(logs_table)

        elif report_type == 'assessments':
            story.append(Paragraph("Summary", self.heading_style))
            summary_data = [["Total Assessments", data['total_assessments']]]
            story.append(Table(summary_data, hAlign='LEFT'))
            story.append(Spacer(1, 0.2 * inch))

            story.append(Paragraph("Domain Averages", self.heading_style))
            averages_table_data = [["Domain", "Average Score"]] + [[domain, avg] for domain, avg in data['domain_averages'].items()]
            table = Table(averages_table_data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lavender),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(table)
            story.append(PageBreak())

            story.append(Paragraph("Detailed Assessments", self.heading_style))
            details_data = [["ID", "Child ID", "Domain", "Score", "Date"]] + [
                [a.id, a.child_id, a.domain, a.score, a.date.strftime('%Y-%m-%d')] for a in data['assessments_list']
            ]
            table = Table(details_data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey)
            ]))
            story.append(table)

            story.append(Spacer(1, 10))
            story.append(Paragraph("PDF export for this report type is not yet implemented.", self.styles['Normal']))

        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

# Global instance
report_generator = ReportGenerator()