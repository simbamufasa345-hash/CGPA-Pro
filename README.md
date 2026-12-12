# Student CGPA Calculator

A responsive, full-stack web application for calculating, storing, managing, and exporting student GPA and cumulative CGPA records. Designed to work seamlessly on both mobile phones and laptops/desktops.

## Features

- **Student & Subject Entry**: Enter Student Name, Register Number, Semester, Subject Name, Credits, and Grade (`O`, `A+`, `A`, `B+`, `B`, `C`, `U`).
- **Automatic Grade Point Conversion**:
  - `O = 10`, `A+ = 9`, `A = 8`, `B+ = 7`, `B = 6`, `C = 5`, `U = 0`
- **Credit-Weighted GPA & Cumulative CGPA**: Live GPA calculation plus cumulative CGPA across all saved semesters for a student's Register Number.
- **Manual & Auto Credit Modes**:
  - **Manual**: Enter credits individually for each subject.
  - **Auto**: Set a uniform credit value for all subjects with one click.
- **Separate Settings Navigation**:
  - Customize Institution Name and Light/Dark theme.
  - Configure default Credit Mode (Manual vs Auto) and Grade Point Scale (Auto 10-point standard vs Manual custom grade points).
- **History Page**: View all saved records, search by Student Name or Register Number, filter by Semester, edit existing records, or delete records.
- **Export to Excel & PDF**: Download individual student reports or the full history as `.xlsx` or `.pdf`.
- **Permanent SQLite Database**: All records and settings are persisted in `cgpa.db`.

## Project Structure

```
.
├── app.py                  # Flask backend API, validation, Excel & PDF export
├── db.py                   # SQLite database initialization and connection helper
├── requirements.txt        # Python dependencies
├── README.md               # Installation and usage instructions
├── templates/
│   └── index.html          # Responsive single-page application template
└── static/
    ├── css/
    │   └── styles.css      # Modern responsive styles (desktop sidebar + mobile bottom nav)
    └── js/
        └── app.js          # Frontend state, live GPA/CGPA, API integration
```

## Installation & Running

1. **Create and activate a virtual environment** (Windows PowerShell):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
3. **Run the application**:
   ```powershell
   python app.py
   ```
4. **Open in browser**:
   Navigate to `http://127.0.0.1:5000`
