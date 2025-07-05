import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
from models import db, User, Child, Complaint, Announcement, Enquiry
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

    def get_system_performance_data(self, start_date=None, end_date=None):
        """Generate system performance metrics (limited to database-derived metrics)"""
        # Database activity metrics
        total_complaints = Complaint.query.count()
        total_announcements = Announcement.query.count()
        total_enquiries = Enquiry.query.count()
        total_users = User.query.count()
        
        # Recent activity (last 30 days)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        recent_complaints = Complaint.query.filter(Complaint.reported_date >= thirty_days_ago).count()
        recent_announcements = Announcement.query.filter(Announcement.publish_date >= thirty_days_ago).count()
        recent_enquiries = Enquiry.query.filter(Enquiry.enquiry_date >= thirty_days_ago).count()
        
        # Daily activity for the last 30 days
        daily_activity = {}
        for i in range(30):
            date = datetime.utcnow() - timedelta(days=i)
            date_str = date.strftime('%Y-%m-%d')
            
            complaints_count = Complaint.query.filter(
                func.date(Complaint.reported_date) == date.date()
            ).count()
            
            announcements_count = Announcement.query.filter(
                func.date(Announcement.publish_date) == date.date()
            ).count()
            
            enquiries_count = Enquiry.query.filter(
                func.date(Enquiry.enquiry_date) == date.date()
            ).count()
            
            daily_activity[date_str] = {
                'complaints': complaints_count,
                'announcements': announcements_count,
                'enquiries': enquiries_count,
                'total': complaints_count + announcements_count + enquiries_count
            }
        
        return {
            'total_database_records': total_complaints + total_announcements + total_enquiries + total_users,
            'recent_activity': {
                'complaints': recent_complaints,
                'announcements': recent_announcements,
                'enquiries': recent_enquiries
            },
            'daily_activity': daily_activity,
            'system_health': 'Good',  # Simplified metric
            'uptime_estimate': '99.5%'  # Placeholder metric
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
        
        # Similar implementations for other report types...
        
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

    def export_to_pdf(self, data, filename, report_type):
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
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

# Global instance
report_generator = ReportGenerator()