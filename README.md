# TalentAI — Event-Driven Resume Intelligence & Scoring Pipeline

## 1. Project Overview
**TalentAI** is a web-based, event-driven candidate screening and resume intelligence platform built with Python, Flask, and AWS services. It automatically extracts text from **PDF, DOCX, and plain-text** resumes, parses structured candidate profiles (name, email, phone, and technical skills from a 24-skill vocabulary) using a regex-based NLP engine, and evaluates every candidate with a **4-dimension scoring model** (*Impact, Brevity, Style, Soft Skills*). Role-based access control (RBAC) gives **HR Admins** full pipeline visibility and CSV reporting, while **Standard Users** manage only their own uploads.

## 2. Problem Statement
HR teams receive hundreds of resumes per opening in inconsistent PDF, Word, and plain-text layouts. Manual screening is slow, subjective, and difficult to scale, while sensitive candidate records must remain accessible only to authorized personnel. TalentAI solves this by automating multi-format intake, consistent multi-dimensional scoring, role-scoped access control, event-driven notifications, and exportable reporting.

## 3. Key Features
- **Multi-Format Extraction:** Extracts text from `.pdf` (`PyPDF2`), `.docx` (`python-docx`), and `.txt` / pasted resumes.
- **Regex NLP Engine:** Identifies candidate name, email, phone number, and matches against a **24-skill technical vocabulary**.
- **Multi-Dimensional Scoring Model (0–100):**
  - **Impact (30%):** Action verbs and quantifiable metrics (`%`, `$`, throughput, latency).
  - **Style (25%):** Standard resume sections and contact completeness.
  - **Soft Skills (25%):** Leadership, teamwork, mentoring, agile, communication signals.
  - **Brevity (20%):** Optimal word count (250–750 words) and bullet formatting.
- **Role-Based Access Control (RBAC):**
  - `admin` (**HR Admin**): Full pipeline dashboard, candidate status updates, delete any record, full SNS logs, and **CSV Export**.
  - `user` (**Standard User**): Upload resumes and manage only their own uploaded candidate records.
- **Event-Driven Notifications (Amazon SNS):** Publishes events for `RESUME_UPLOADED_AND_SCORED`, `HIGH_TALENT_CANDIDATE_ALERT` (score >= 80), `CANDIDATE_STATUS_UPDATED`, and `CSV_REPORT_EXPORTED`.
- **Dual Mode:** Runs seamlessly on AWS (DynamoDB + SNS via IAM Instance Profile) or in **Local Demo Mode** (`instance/demo_data.json` + simulated SNS logs).

## 4. Technology Stack
- **Backend:** Python 3, Flask, Werkzeug, PyPDF2, python-docx
- **AWS SDK:** Boto3 (default credential provider chain)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Database:** Amazon DynamoDB (AWS Mode) / Persistent JSON in `instance/demo_data.json` (Local Demo Mode)
- **Notifications:** Amazon SNS (AWS Mode) / Local Event Simulation (Local Demo Mode)
- **Cloud Hosting & Security:** Amazon EC2, Gunicorn + Nginx, AWS IAM Roles & Instance Profiles

## 5. Project Folder Structure
```text
TalentAI/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── upload.html
│   ├── candidate_detail.html
│   └── activity.html
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   └── script.js
│   └── images/
└── instance/
    └── demo_data.json
```

## 6. Application Architecture
1. **Client Tier:** Responsive HTML5/CSS3/JS interface communicates with Flask REST APIs (`/api/candidates/*`, `/api/analytics`, `/api/activity`, `/api/auth/*`).
2. **Application Tier (EC2 + Gunicorn + Flask):** Handles authentication/RBAC, multi-format text extraction, regex NLP parsing, and 4D scoring in `app.py`.
3. **Data Tier (Amazon DynamoDB):** Persists users, candidate profiles/scores, and activity logs.
4. **Event Tier (Amazon SNS):** Emits real-time notifications when resumes are scored, high-talent candidates (>= 80) are detected, statuses change, or CSV reports are exported.

## 7. DynamoDB Table Design

| Table Name | Partition Key | Key Attributes |
|---|---|---|
| `TalentAI_Users` | `user_id` (String) | `email`, `name`, `role` (`admin` \| `user`), `password_hash`, `created_at` |
| `TalentAI_Candidates` | `candidate_id` (String) | `uploaded_by`, `candidate_name`, `email`, `phone`, `job_role`, `skills` (List), `scores` (Map), `status`, `word_count`, `created_at` |
| `TalentAI_ActivityLogs` | `log_id` (String) | `event_type`, `actor_email`, `candidate_id`, `summary`, `sns_status`, `sns_message_id`, `timestamp` |

### AWS CLI Table Creation Commands
```bash
aws dynamodb create-table \
  --table-name TalentAI_Users \
  --attribute-definitions AttributeName=user_id,AttributeType=S \
  --key-schema AttributeName=user_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST --region us-east-1

aws dynamodb create-table \
  --table-name TalentAI_Candidates \
  --attribute-definitions AttributeName=candidate_id,AttributeType=S \
  --key-schema AttributeName=candidate_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST --region us-east-1

aws dynamodb create-table \
  --table-name TalentAI_ActivityLogs \
  --attribute-definitions AttributeName=log_id,AttributeType=S \
  --key-schema AttributeName=log_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST --region us-east-1
```

## 8. IAM Role & Permission Requirements
Attach an **IAM Role (EC2 Instance Profile)** to the EC2 instance with the following least-privilege policy (never hardcode access keys):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "TalentAIDynamoDBAccess",
      "Effect": "Allow",
      "Action": [
        "dynamodb:DescribeTable",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:DeleteItem",
        "dynamodb:Scan",
        "dynamodb:Query"
      ],
      "Resource": [
        "arn:aws:dynamodb:us-east-1:*:table/TalentAI_Users",
        "arn:aws:dynamodb:us-east-1:*:table/TalentAI_Candidates",
        "arn:aws:dynamodb:us-east-1:*:table/TalentAI_ActivityLogs"
      ]
    },
    {
      "Sid": "TalentAISNSPublish",
      "Effect": "Allow",
      "Action": [
        "sns:Publish"
      ],
      "Resource": "arn:aws:sns:us-east-1:*:TalentAI-Events"
    }
  ]
}
```

## 9. SNS Topic Configuration
```bash
aws sns create-topic --name TalentAI-Events --region us-east-1
aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:<ACCOUNT_ID>:TalentAI-Events \
  --protocol email \
  --notification-endpoint hr-alerts@example.com
```

## 10. Local Installation Instructions
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

## 11. How to Run the Application (Local Demo Mode)
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your browser.
- **Demo HR Admin:** `admin@talentai.io` / `Admin@123`
- **Demo Standard User:** `recruiter@talentai.io` / `User@123`

## 12. AWS EC2 Deployment Steps
1. Launch an Amazon Linux 2023 or Ubuntu EC2 instance and attach the IAM Instance Profile from Section 8.
2. Open inbound ports `22` (SSH) and `80` (HTTP) in the Security Group.
3. Install Python 3, pip, git, and Nginx:
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-pip nginx git
   ```
4. Clone the repository, create `.venv`, and install `requirements.txt`.
5. Export environment variables (Section 13) and start Gunicorn:
   ```bash
   gunicorn --workers 3 --bind 127.0.0.1:8000 app:app
   ```
6. Configure Nginx reverse proxy to `http://127.0.0.1:8000`.

## 13. Environment Variable Configuration
| Variable | Description | Default |
|---|---|---|
| `FLASK_SECRET_KEY` | Flask session signing key | `talentai-dev-secret-change-in-prod` |
| `AWS_REGION` | AWS region for DynamoDB & SNS | `us-east-1` |
| `DYNAMODB_USERS_TABLE` | DynamoDB users table name | `TalentAI_Users` |
| `DYNAMODB_CANDIDATES_TABLE` | DynamoDB candidates table name | `TalentAI_Candidates` |
| `DYNAMODB_ACTIVITY_TABLE` | DynamoDB activity log table name | `TalentAI_ActivityLogs` |
| `SNS_TOPIC_ARN` | Amazon SNS topic ARN | `""` (empty in local mode) |
| `TALENTAI_LOCAL_DEMO` | `auto`, `true`, or `false` | `auto` |

## 14. Testing Instructions
1. Verify health endpoint: `GET http://127.0.0.1:5000/api/health`
2. Sign in as Standard User, upload a resume on `/upload`, and verify extraction + 4D scoring + SNS simulation log.
3. Sign in as HR Admin, verify full pipeline visibility, update candidate status, export CSV (`/api/candidates/export`), and inspect `/activity`.
