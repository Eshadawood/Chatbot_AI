import json
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from openai import OpenAI
from dotenv import load_dotenv
import os
from datetime import datetime, timedelta
import re

# Google Calendar
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Load API keys
load_dotenv()


client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Load credentials from .env
google_credentials = json.loads(os.getenv("GOOGLE_CREDENTIALS"))
google_token = os.getenv("GOOGLE_TOKEN")

SCOPES = ['https://www.googleapis.com/auth/calendar']
creds = None

if google_token:
    creds = Credentials.from_authorized_user_info(json.loads(google_token), SCOPES)

if not creds or not creds.valid:
    flow = InstalledAppFlow.from_client_config(google_credentials, SCOPES)
    creds = flow.run_local_server(port=0)

service = build('calendar', 'v3', credentials=creds)


# -------- PDF Generator --------
def generate_pdf(content: str):
    file_path = "generated_report.pdf"
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=60, bottomMargin=40)

    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle("Heading", parent=styles["Heading1"], fontSize=18, alignment=TA_CENTER, spaceAfter=20)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=12, leading=15, spaceAfter=10)

    elements = []
    lines = [line.strip() for line in content.strip().split("\n") if line.strip()]

    for i, line in enumerate(lines):
        if i == 0:  # First line → heading
            elements.append(Paragraph(line, heading_style))
            elements.append(Spacer(1, 20))
            continue

        bullet_match = re.match(r"^[-*]\s+(.*)", line)
        number_match = re.match(r"^\d+[\.\)]\s+(.*)", line)

        if bullet_match:
            elements.append(ListFlowable([ListItem(Paragraph(bullet_match.group(1), body_style))]))
        elif number_match:
            elements.append(ListFlowable([ListItem(Paragraph(number_match.group(1), body_style))], bulletType="1"))
        else:
            elements.append(Paragraph(line, body_style))
            elements.append(Spacer(1, 10))

    doc.build(elements)
    with open(file_path, "wb") as f:
        f.write(buffer.getvalue())
    return file_path


# -------- Meeting Scheduler (Google Calendar) --------
def schedule_meeting(title: str, date: str, time: str, participants: list, location: str = None):
    try:
        meeting_datetime = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
        end_datetime = meeting_datetime + timedelta(hours=1)
    except ValueError:
        return "❌ Invalid date/time format. Use YYYY-MM-DD for date and HH:MM for time."

    event = {
        'summary': title,
        'location': location,
        'start': {'dateTime': meeting_datetime.isoformat(), 'timeZone': 'Asia/Karachi'},
        'end': {'dateTime': end_datetime.isoformat(), 'timeZone': 'Asia/Karachi'},
        'attendees': [{'email': p} for p in participants],
        'reminders': {'useDefault': True},
    }

    created_event = service.events().insert(calendarId='primary', body=event, sendUpdates='all').execute()
    link = created_event.get('htmlLink')
    return f"📅 Meeting '{title}' scheduled on {meeting_datetime.strftime('%B %d, %Y at %I:%M %p')}.\nLocation: {location or 'Not specified'}\nMeeting Link: {link}"


# -------- Tool Definitions --------
tools = [
    {
        "type": "function",
        "function": {
            "name": "generate_pdf",
            "description": "Generate a formatted PDF document from the given text.",
            "parameters": {
                "type": "object",
                "properties": {"content": {"type": "string", "description": "Text content for the PDF"}},
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_meeting",
            "description": "Schedule a meeting in Google Calendar with given details.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "date": {"type": "string"},
                    "time": {"type": "string"},
                    "participants": {"type": "array", "items": {"type": "string"}},
                    "location": {"type": "string"},
                },
                "required": ["title", "date", "time", "participants"],
            },
        },
    },
]


# -------- Chatbot Reply Function (for Streamlit) --------
messages = []

def chatbot_reply(user_message: str):
    global messages
    messages.append({"role": "user", "content": user_message})

    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        tools=tools,
        tool_choice="auto"
    )
    msg = resp.choices[0].message

    if not msg.tool_calls:
        messages.append({"role": "assistant", "content": msg.content})
        return msg.content

    tool_result = None
    for tool_call in msg.tool_calls:
        args = json.loads(tool_call.function.arguments)
        if tool_call.function.name == "generate_pdf":
            file_path = generate_pdf(args["content"])
            tool_result = f"✅ PDF saved as: {file_path}"
        elif tool_call.function.name == "schedule_meeting":
            tool_result = schedule_meeting(args["title"], args["date"], args["time"], args["participants"], args.get("location"))

        messages += [msg, {"role": "tool", "tool_call_id": tool_call.id, "content": tool_result}]

    follow_up = client.chat.completions.create(model="gpt-4o-mini", messages=messages)
    messages.append({"role": "assistant", "content": follow_up.choices[0].message.content})

    return follow_up.choices[0].message.content
