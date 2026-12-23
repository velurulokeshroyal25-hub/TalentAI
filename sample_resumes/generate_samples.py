"""Generate realistic PDF, DOCX, and TXT sample resumes for testing TalentAI."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SAMPLE_DIR = Path(__file__).resolve().parent

RESUMES = {
    "maya_lin_senior_backend.txt": """Maya Lin
maya.lin@cloudmail.io | +1 (415) 555-0192 | San Francisco, CA

SUMMARY
Senior Backend Engineer with 6+ years of experience building scalable, event-driven cloud systems.
Proactive leader passionate about automation, reliability, and mentoring cross-functional engineering teams.

EXPERIENCE
Senior Software Engineer | Nimbus Cloud Systems | 2022 - Present
- Architected Python and Flask microservices on AWS deployed with Docker and Kubernetes, supporting 120,000+ daily active users.
- Reduced API p95 latency by 42% by refactoring PostgreSQL queries and optimizing REST API pagination.
- Automated CI/CD deployment pipelines on Linux, cutting release time from 45 minutes to 6 minutes.
- Mentored 5 junior engineers, led agile sprint planning, and presented technical roadmaps to executive stakeholders.

Software Engineer | Vector Analytics | 2019 - 2022
- Built data analysis pipelines using Python, Pandas, and SQL, saving analysts 18 hours per week.
- Collaborated with frontend developers using React, TypeScript, HTML, and CSS to ship real-time dashboards.
- Resolved critical production incidents via systematic root-cause troubleshooting and thorough documentation.

SKILLS
Python, SQL, Flask, AWS, Docker, Kubernetes, Git, Linux, REST API, Data Analysis, Pandas, PostgreSQL, CI/CD, React, TypeScript, HTML, CSS

EDUCATION
M.S. in Computer Science, Stanford University

PROJECTS
- Open-Source Resume Parser: Built an ML classification pipeline with TensorFlow and Machine Learning achieving 93% accuracy.
""",
    "arjun_mehta_ml_engineer.docx": """Arjun Mehta
arjun.mehta@datadev.org | +91 98765 43210 | Bengaluru, India

PROFILE
Machine Learning Engineer with 4 years of experience delivering production NLP and predictive modeling systems.
Analytical and adaptable problem-solver who thrives in fast-paced, agile environments.

WORK HISTORY
Machine Learning Engineer | InsightAI Labs | 2022 - Present
- Engineered a TensorFlow recommendation engine that increased customer conversion by 24% and generated $1.4M in annual revenue.
- Deployed containerized inference services on AWS with Docker and Flask REST APIs handling 3x peak traffic.
- Collaborated cross-functionally with product managers and stakeholders to prioritize quarterly ML deliverables.

Data Analyst | FinPulse | 2020 - 2022
- Developed automated SQL and Pandas reporting scripts, reducing manual reconciliation errors by 35%.
- Designed KPI dashboards and communicated analytical insights to non-technical leadership teams.

TECHNICAL SKILLS
Python, Machine Learning, Data Analysis, Pandas, TensorFlow, SQL, PostgreSQL, Flask, Django, AWS, Docker, Git, Linux, REST API

EDUCATION
B.Tech in Computer Science and Engineering, IIT Madras

CERTIFICATIONS
AWS Certified Solutions Architect - Associate
""",
    "claire_dupont_fullstack.pdf": """Claire Dupont
claire.dupont@webforge.dev | (212) 555-0148 | New York, NY

SUMMARY
Full-Stack Software Engineer with 5 years of experience creating accessible, high-throughput web applications.
Strong communicator with end-to-end ownership mindset and agile delivery discipline.

EXPERIENCE
Full-Stack Engineer | BrightPath Software | 2021 - Present
- Built customer portal in React, TypeScript, JavaScript, Node.js, HTML, and CSS serving 85,000+ users.
- Accelerated checkout workflows by 31% by redesigning REST API endpoints backed by PostgreSQL and SQL indexing.
- Implemented CI/CD pipelines and Git workflows, reducing deployment rollbacks by 50%.
- Partnered closely with UX designers, coached 3 interns, and managed tight product launch deadlines.

Software Developer | CodeCraft Studio | 2019 - 2021
- Maintained backend services in Java and C++ on Linux servers with Docker containerization.
- Improved automated test coverage from 52% to 88% through proactive refactoring.

SKILLS
Java, JavaScript, TypeScript, C++, SQL, React, Node.js, HTML, CSS, Docker, Git, Linux, REST API, PostgreSQL, CI/CD

EDUCATION
B.S. in Software Engineering, Columbia University

PROJECTS
- Real-Time Task Board: Shipped collaborative Kanban app supporting 10,000+ concurrent sockets.
""",
    "jordan_lee_junior_draft.txt": """Jordan Lee
jordan.lee@example.com

About Me
I am looking for my first job in tech. I worked on a school website using HTML and CSS.
I like working with computers and I learned some Python in class.
My goal is to join a good team where I can grow my career and learn more software skills.
I helped my friends debug a small script and I always try my best to finish homework on time.
""",
}


def write_txt(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")


def write_docx(path: Path, text: str) -> None:
    doc = Document()
    for line in text.strip().splitlines():
        doc.add_paragraph(line)
    doc.save(str(path))


def write_pdf(path: Path, text: str) -> None:
    pdf = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 48
    pdf.setFont("Helvetica", 10)
    for line in text.strip().splitlines():
        # Simple line wrap around 92 chars
        chunks = [line[i : i + 92] for i in range(0, len(line), 92)] or [""]
        for chunk in chunks:
            if y < 48:
                pdf.showPage()
                pdf.setFont("Helvetica", 10)
                y = height - 48
            pdf.drawString(48, y, chunk)
            y -= 14
    pdf.save()


def generate_all(output_dir: Path | None = None) -> list[Path]:
    target = output_dir or SAMPLE_DIR
    target.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for filename, content in RESUMES.items():
        dest = target / filename
        if filename.endswith(".txt"):
            write_txt(dest, content)
        elif filename.endswith(".docx"):
            write_docx(dest, content)
        elif filename.endswith(".pdf"):
            write_pdf(dest, content)
        created.append(dest)
    return created


if __name__ == "__main__":
    files = generate_all()
    print(f"Generated {len(files)} sample resumes:")
    for f in files:
        print(f"  - {f}")
