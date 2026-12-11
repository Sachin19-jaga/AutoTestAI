# AutoTestAI – AI-Powered Automated API Testing System

AutoTestAI is an AI-assisted API testing system that automatically analyzes API specifications, generates test cases, executes API requests, detects bugs, identifies possible root causes, and produces detailed test reports.

The project combines rule-based testing, Large Language Models (LLMs), and machine learning-based anomaly detection to improve API testing and reduce manual effort.

## Key Features

- **OpenAPI Specification Analysis:** Parses API documentation and identifies endpoints, parameters, and request details.
- **Automated Test Generation:** Generates test cases using rule-based techniques and LLM assistance.
- **Test Execution:** Executes generated API test cases and compares actual responses with expected results.
- **Bug Detection:** Identifies response mismatches, validation issues, authorization problems, and other API defects.
- **Root Cause Analysis:** Uses an LLM to explain detected issues and suggest possible fixes.
- **Anomaly Detection:** Uses a custom NumPy-based Isolation Forest implementation to identify unusual API behavior.
- **Browser Testing:** Uses Playwright with installed Microsoft Edge for dashboard testing.
- **Web Dashboard:** Provides a simple interface to start test runs, view results, inspect bugs, and access reports.
- **HTML Reports:** Generates detailed reports containing test results, bug findings, severity, and analysis.

## System Architecture

```text
          OpenAPI Specification
                    |
                    v
          OpenAPI Parser
                    |
                    v
          Requirement Analyzer
                    |
                    v
          Test Case Generator
          /               \
   Rule-Based             LLM
          \               /
                    |
                    v
             Test Executor
                    |
                    v
              Bug Detector
                    |
                    v
           Root Cause Analysis
                    |
                    v
           Anomaly Detection
                    |
                    v
             HTML Report
                    |
                    v
              Web Dashboard
```

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| AI / LLM | Ollama, Qwen 2.5 3B |
| Machine Learning | NumPy, Isolation Forest |
| API Specification | OpenAPI, Swagger |
| Browser Automation | Playwright, Microsoft Edge |
| Frontend | HTML, CSS, JavaScript |
| Reports | HTML |
| Version Control | Git, GitHub |

## Project Structure

```text
AutoTestAI/
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   └── test_generator.py
│   │   ├── static/
│   │   │   └── index.html
│   │   ├── main.py
│   │   └── openapi_parser.py
│   │
│   ├── data/
│   ├── evaluate_sources.py
│   ├── rca_rating.py
│   ├── run_phase6.py
│   └── run_suite.py
│
├── demo_app/
│   ├── bugs.json
│   └── main.py
│
├── docs/
│   └── AutoTestAI_Final_Project_Report.pdf
│
└── .gitignore
```

## Evaluation Results

### Test Generation Comparison

| Method | Generated Tests | Planted Bugs Found |
|---|---:|---:|
| Rule-Based | 45 | 14/14 |
| LLM-Only | 12 | 5/14 |
| Combined | 57 | 14/14 |
| Manual Baseline | 20 | 13/14 |

The combined approach achieved complete planted-bug coverage in the evaluation, matching the rule-based approach. LLM assistance contributed additional test ideas and explanations.

### Root Cause Analysis Evaluation

- Findings rated: 21
- Fully correct: 67%
- Partly correct: 4 findings
- Incorrect: 3 findings
- Overall weighted score: 76%

These ratings are provisional assessments, not independent source-code verification.

### Anomaly Detection

A custom NumPy-based Isolation Forest implementation was evaluated using controlled experiments.

At a contamination setting of 0.10, the best observed F1-score was 0.36 in the controlled experiment.

## Running the Project

### Prerequisites

- Python
- Git
- Ollama (for local LLM functionality)
- Microsoft Edge (for the browser automation setup)

### 1. Clone the Repository

```bash
git clone https://github.com/Sachin19-jaga/AutoTestAI.git
cd AutoTestAI
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 4. Start the Demo API

Open a separate terminal:

```powershell
cd demo_app
python -m uvicorn main:app --host 127.0.0.1 --port 9000
```

### 5. Start AutoTestAI

Open another terminal:

```powershell
cd backend
python -m uvicorn app.main:app --reload
```

### 6. Open the Dashboard

Visit:

http://127.0.0.1:8000

The dashboard allows you to start test runs, view detected bugs, inspect run history, and access generated reports.

> Note: Install the required Python dependencies from the project's requirements file. Ollama and the configured Qwen model are required for local LLM-assisted functionality.

## Current Limitations

- The executor contains Demo Shop-specific setup and authentication assumptions; generic testing of arbitrary APIs is not yet fully supported.
- Root cause explanations are LLM-generated hypotheses and require manual verification.
- Anomaly detection results depend on the baseline and experiment configuration.
- LangGraph orchestration was not used in the final execution; a plain Python state-machine implementation was used instead.
- The custom Isolation Forest implementation uses NumPy because the scikit-learn installation was blocked by the Windows environment.

## Future Enhancements

- Support for multiple external APIs.
- Generic authentication and authorization handling.
- Improved nested OpenAPI schema support.
- More advanced bug classification and root cause verification.
- CI/CD pipeline integration.
- Enhanced test coverage and reporting.

## Project Report

The detailed project report is available here:

[`AutoTestAI_Final_Project_Report.pdf`](docs/AutoTestAI_Final_Project_Report.pdf)

## Author

**Jagadish J**

Final-Year B.E. Computer Science and Engineering Student – 2027

## License

This project is currently maintained as an academic project. Licensing terms can be added when the project is prepared for public distribution.
