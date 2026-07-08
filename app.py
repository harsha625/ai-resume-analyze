import json
import os
import re
import sqlite3
import time
from datetime import datetime
from io import BytesIO

from docx import Document
from fpdf import FPDF
from flask import Flask, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename
import pdfplumber

app = Flask(__name__)

UPLOAD_FOLDER = "resumes"
DB_FILE = "analysis_history.db"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT,
            job_description TEXT,
            score REAL,
            matched TEXT,
            missing TEXT,
            suggestions TEXT,
            resume_preview TEXT,
            created_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def normalize_text(text):
    cleaned = re.sub(r"[^\w\s]", " ", text)
    return cleaned.lower().strip()


def extract_pdf(pdf_path):
    text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + " "
    return text.strip()



def extract_docx(docx_path):
    doc = Document(docx_path)
    text = ""

    for para in doc.paragraphs:
        text += para.text + " "

    return text.strip()


def generate_ai_suggestions(job_text, resume_text, missing):
    suggestions = []
    cloud_keywords = {"cloud", "aws", "azure", "gcp", "google cloud", "amazon web services"}

    if "docker" in job_text or "containers" in job_text or "docker" in missing:
        suggestions.append("Learn Docker")

    if (
        "github" in job_text
        or "git" in job_text
        or "version control" in job_text
        or not any(k in resume_text for k in ["github", "gitlab"])
    ):
        suggestions.append("Add GitHub projects")

    if any(k in job_text for k in cloud_keywords) or any(k in missing for k in cloud_keywords):
        suggestions.append("Mention cloud technologies")

    if not suggestions:
        suggestions.append("Consider strengthening key areas for this role")

    return suggestions


def store_analysis(file_name, job_description, score, matched, missing, suggestions, resume_preview):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO analyses (file_name, job_description, score, matched, missing, suggestions, resume_preview, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            file_name,
            job_description,
            score,
            json.dumps(matched),
            json.dumps(missing),
            json.dumps(suggestions),
            resume_preview,
            datetime.utcnow().isoformat(),
        ),
    )
    conn.commit()
    analysis_id = cursor.lastrowid
    conn.close()
    return analysis_id


def get_recent_history(limit=5):
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, file_name, score, created_at FROM analyses ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return rows


def get_analysis(analysis_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
    conn.close()
    return row


def build_pdf(report):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, "Resume Analysis Report", ln=True, align="C")
    pdf.ln(5)

    pdf.set_font("Arial", "", 12)
    pdf.cell(0, 8, f"File: {report['file_name']}", ln=True)
    pdf.cell(0, 8, f"Score: {report['score']}%", ln=True)
    pdf.cell(0, 8, f"Date: {report['created_at']}", ln=True)
    pdf.ln(5)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Job Description", ln=True)
    pdf.set_font("Arial", "", 11)
    pdf.multi_cell(0, 6, report["job_description"])
    pdf.ln(3)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Matched Skills", ln=True)
    pdf.set_font("Arial", "", 11)
    pdf.multi_cell(0, 6, ", ".join(report["matched"]))
    pdf.ln(3)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Missing Skills", ln=True)
    pdf.set_font("Arial", "", 11)
    pdf.multi_cell(0, 6, ", ".join(report["missing"]))
    pdf.ln(3)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "AI Suggestions", ln=True)
    pdf.set_font("Arial", "", 11)
    pdf.multi_cell(0, 6, "\n".join(report["suggestions"]))
    pdf.ln(3)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Resume Preview", ln=True)
    pdf.set_font("Arial", "", 10)
    pdf.multi_cell(0, 5, report["resume_preview"])

    buffer = BytesIO()
    buffer.write(pdf.output(dest='S').encode('latin-1'))
    buffer.seek(0)
    return buffer


@app.route("/", methods=["GET", "POST"])
def home():
    result = None
    history = get_recent_history()

    if request.method == "POST":
        file = request.files.get("resume")
        job_description = request.form.get("job", "").strip()

        if not file or file.filename == "":
            return "Please upload a resume."

        filename = secure_filename(file.filename)
        timestamp = int(time.time())
        saved_filename = f"{timestamp}_{filename}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], saved_filename)
        file.save(filepath)

        if filename.lower().endswith(".pdf"):
            resume_text = extract_pdf(filepath)
        elif filename.lower().endswith(".docx"):
            resume_text = extract_docx(filepath)
        else:
            return "Only PDF and DOCX files are supported."

        normalized_job = normalize_text(job_description)
        normalized_resume = normalize_text(resume_text)

        job_words = set(normalized_job.split()) if normalized_job else set()
        resume_words = set(normalized_resume.split())

        matched = sorted(job_words.intersection(resume_words))
        missing = sorted(job_words - resume_words)

        score = round((len(matched) / len(job_words)) * 100, 2) if job_words else 0
        suggestions = generate_ai_suggestions(normalized_job, normalized_resume, missing)
        preview_text = resume_text[:3000].strip()

        analysis_id = store_analysis(
            file_name=filename,
            job_description=job_description,
            score=score,
            matched=matched,
            missing=missing,
            suggestions=suggestions,
            resume_preview=preview_text,
        )

        result = {
            "analysis_id": analysis_id,
            "file_name": filename,
            "score": score,
            "matched": matched,
            "missing": missing,
            "suggestions": suggestions,
            "resume_preview": preview_text,
        }

    return render_template("index.html", result=result, history=history)


@app.route("/history")
def history_view():
    history = get_recent_history(limit=50)
    return render_template("history.html", history=history)


@app.route("/download/<int:analysis_id>")
def download_report(analysis_id):
    row = get_analysis(analysis_id)
    if row is None:
        return "Analysis not found.", 404

    report = {
        "file_name": row["file_name"],
        "job_description": row["job_description"],
        "score": row["score"],
        "matched": json.loads(row["matched"]),
        "missing": json.loads(row["missing"]),
        "suggestions": json.loads(row["suggestions"]),
        "resume_preview": row["resume_preview"],
        "created_at": row["created_at"],
    }
    pdf_buffer = build_pdf(report)
    download_name = f"resume_analysis_{analysis_id}.pdf"
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=download_name,
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)


if __name__ == "__main__":
    app.run(debug=True)