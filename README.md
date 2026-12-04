# Blockchain-Based Resume Verification Platform

An AI-powered recruitment platform built using **Python, Django, Blockchain, and Google Gemini AI**. The system combines blockchain-based resume integrity verification with AI-powered job matching and candidate assessment to support a more transparent recruitment process.

Jobseekers can create or upload resumes, explore job opportunities, receive AI-based job matching results, and check their readiness for specific roles. Employers can post jobs, review applications, verify resume integrity, request clarifications, and assess candidate eligibility.

## 🚀 Key Features

### 1. Secure Resume Creation and Upload
- Jobseekers can create professional resumes using the resume builder.
- Upload existing resumes to the platform.
- Generate cryptographic hashes for resume verification.
- Store resume verification records on the blockchain.
- Support resume integrity checking through blockchain records.

### 2. AI-Based Job Matching and Search
- Browse available job opportunities.
- Select a created or uploaded resume for job matching.
- Compare resume skills with job descriptions.
- Generate job match scores.
- Display AI-generated explanations of matching results.

### 3. AI Readiness Analysis
- Check readiness for individual job roles after applying.
- Generate a readiness score for each role.
- Identify candidate strengths and areas for improvement.
- Highlight resume risk signals.
- Display AI-generated assessment explanations.

### 4. Blockchain Resume Verification and AI Recommendations
- Employers can verify resumes submitted with job applications.
- Compare the current resume hash with the blockchain-stored hash.
- Identify mismatches that may indicate resume modifications.
- Display blockchain verification information.
- Provide AI recommendations for resumes with detected inconsistencies.

### 5. AI Clarification Requests
- Identify resume fields that require clarification.
- Generate clarification questions using AI.
- Send clarification requests to jobseekers.
- Allow jobseekers to submit responses.
- Enable employers to review submitted answers.

### 6. AI Eligibility Assessment
- Assess applicants for individual job postings.
- Generate AI-based eligibility scores.
- Identify candidate strengths and skill gaps.
- Provide explanations to support employer evaluation.

## 👥 Application Modules

### Jobseeker Module
- Jobseeker registration and OTP verification.
- Login and personalized dashboard.
- Profile management.
- Create, edit, and view resumes.
- Upload existing resumes.
- Blockchain-based resume verification.
- Browse and search job opportunities.
- AI-based job matching and score explanations.
- Apply for available jobs.
- Track application status.
- AI readiness analysis.
- View and respond to clarification requests.
- Feedback submission.
- AI API configuration.

### Employer Module
- Employer registration and OTP verification.
- Employer login and dashboard.
- Employer profile management.
- Create and manage job postings.
- View received job applications.
- Review applicant resumes.
- Blockchain-based resume verification.
- View resume verification results and transaction details.
- AI-based trust recommendations.
- Generate clarification requests.
- Review jobseeker clarification responses.
- AI-based candidate eligibility assessment.
- Accept, reject, and shortlist applicants.
- View application statistics and feedback.
- AI API configuration.

### Admin Module
- Admin login and dashboard.
- View registered jobseekers.
- View registered employers.
- Manage pending jobseeker registrations.
- Approve or reject jobseeker accounts.
- Manage pending employer registrations.
- View employer ID proof.
- Approve or reject employer accounts.
- View jobseeker feedback.
- View employer feedback.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | Django |
| Frontend | HTML, CSS, JavaScript, Bootstrap |
| Database | Configured Django database |
| Blockchain | Ethereum-compatible blockchain |
| Smart Contracts | Solidity |
| Blockchain Interaction | Web3.py |
| Local Blockchain | Ganache |
| AI Integration | Google Gemini API |
| Version Control | Git, GitHub |

## 🔗 Blockchain Verification Workflow

The platform uses cryptographic hashing and blockchain records to support resume integrity verification.

1. A jobseeker creates or uploads a resume.
2. The application generates a cryptographic hash of the resume.
3. The resume verification record is submitted to the blockchain through a smart contract.
4. An employer initiates resume verification when reviewing an application.
5. The application compares the current resume hash with the stored blockchain hash.
6. The verification result helps identify whether the resume matches its original recorded version.

Blockchain provides a tamper-evident record for verification. It does not independently prove that the original resume information is truthful.

## 🤖 AI Integration

Google Gemini AI is used to support recruitment-related analysis, including:

- Resume and job description comparison.
- Job matching scores and explanations.
- Candidate readiness analysis.
- Resume strengths and improvement suggestions.
- Resume risk signal explanations.
- AI recommendations for detected resume inconsistencies.
- Clarification question generation.
- Candidate eligibility assessment.

## 🔄 Application Workflow

### Jobseeker Workflow

1. Register and verify the account using OTP.
2. Log in after the required account approval.
3. Create a resume or upload an existing resume.
4. Generate and store the resume verification record on the blockchain.
5. Browse available job postings.
6. Select a resume and perform AI-based job matching.
7. Apply for a suitable job.
8. Check the AI readiness analysis.
9. Respond to employer clarification requests when required.
10. Track application status.

### Employer Workflow

1. Register and verify the employer account.
2. Access the dashboard after approval.
3. Create and manage job postings.
4. Receive job applications.
5. Review applicant resumes.
6. Verify resume integrity using blockchain records.
7. Review AI recommendations and clarification responses.
8. Evaluate candidate eligibility using AI.
9. Accept, reject, or shortlist applicants.

## 📁 Project Structure

The following folders are visible in the GitHub repository:

```text
Blockchain_resume_verification/
│
├── adminapp/
├── aiapp/
├── assets/
├── blockchain/
├── blockchain_resume/
├── employerapp/
├── mainapp/
├── scripts/
├── userapp/
│
├── .gitignore
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/KASIMKOTA-SRILAKSHMI/Blockchain_resume_verification.git
```

### 2. Navigate to the Project

```bash
cd Blockchain_resume_verification
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### 4. Install Dependencies

If the repository contains a `requirements.txt` file:

```bash
pip install -r requirements.txt
```

Install any additional dependencies required by the project configuration.

### 5. Configure the Application

- Configure the Django settings and database.
- Set up the required environment variables.
- Configure the Gemini API key.
- Configure the blockchain RPC connection.
- Deploy or configure the required smart contract.
- Update the contract address and ABI wherever required by the application.

Keep API keys, passwords, private keys, and other sensitive credentials outside GitHub.

### 6. Apply Database Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 7. Run the Application

```bash
python manage.py runserver
```

Open the local development URL displayed in the terminal.

**Note:** The exact dependency list, environment variable names, database configuration, smart contract deployment details, and other project-specific settings should be followed from the source code.

To display screenshots directly in this README on GitHub, add the actual image files to a repository folder such as `screenshots/` and reference their paths using Markdown image syntax.

## 🔐 Security Considerations

- Keep API keys and private credentials secure.
- Do not commit `.env` files or sensitive information.
- Protect user and employer account information.
- Use appropriate access control for each application role.
- Blockchain verification helps identify changes to recorded resume content; it does not guarantee the accuracy of the original information.
- AI-generated scores and recommendations should support, not replace, human recruitment decisions.

## 🎯 Project Objective

The main objective of this project is to improve the recruitment process by combining blockchain-based resume integrity verification and AI-assisted candidate evaluation.

The platform aims to help jobseekers understand their suitability for job opportunities while providing employers with tools to verify resume records, review applications, identify inconsistencies, and make more informed recruitment decisions.

## 🔮 Future Enhancements

- Integration with additional recruitment platforms.
- Enhanced resume parsing and skill extraction.
- Improved candidate recommendation mechanisms.
- Advanced recruitment analytics.
- Deployment on a production blockchain network.

## 👩‍💻 Author

**KASIMKOTA SRILAKSHMI**

GitHub: [KASIMKOTA-SRILAKSHMI](https://github.com/KASIMKOTA-SRILAKSHMI)

**Project:** Blockchain-Based Resume Verification Platform

**Technologies:** Python, Django, Blockchain, Web3.py, Solidity, and Google Gemini AI.
