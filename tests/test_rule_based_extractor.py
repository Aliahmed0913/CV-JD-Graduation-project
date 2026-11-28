import json
import io
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils.contract_validator import validate_against_template
from utils.cv_jd_extractor import extract_cv_data, extract_jd_data
from utils.document_reader import read_uploaded_document
from utils.extraction_service import extract_documents
from utils.onet_reference import find_onet_terms, load_onet_terms

ROOT = Path(__file__).resolve().parents[1]

CV_SAMPLE = """Alex Johnson
alex.johnson@example.com | +20 100 123 4567
Location: Cairo, Egypt
https://www.linkedin.com/in/alex-johnson

PROFESSIONAL SUMMARY
Entry-level SOC Analyst with hands-on experience in security monitoring and incident response.

SKILLS
Python, SQL, Linux, Splunk, Wazuh, Communication

WORK EXPERIENCE
SOC Analyst Intern | Secure Company | Cairo, Egypt
Jan 2023 - Present
- Monitor security alerts using Splunk and Wazuh.
- Investigate incidents and document findings.

EDUCATION
Bachelor's degree in Computer Science | Cairo University
2019 - 2023

CERTIFICATIONS
CompTIA Security+ (in progress)

LANGUAGES
English - Advanced
Arabic - Native

PROJECTS
Home SOC Lab
- Built a monitoring lab using Wazuh, Sysmon, and Windows Event Logs.
"""

JD_SAMPLE = """SOC Analyst
Company: Example Security
Location: Cairo, Egypt
Employment Type: Full-time
Work Arrangement: Hybrid

JOB SUMMARY
We are looking for a SOC Analyst to monitor and investigate security events.

RESPONSIBILITIES
- Monitor security alerts using SIEM tools.
- Investigate incidents and prepare incident reports.

REQUIREMENTS
- 2+ years of experience in a security operations role.
- Experience with Splunk, Linux, Python, and SIEM.
- Bachelor's degree in Computer Science or a related field.
- Strong communication and problem solving skills.

PREFERRED QUALIFICATIONS
- Experience with Wazuh and threat hunting is preferred.
- CompTIA Security+ certification is a plus.
- Advanced English proficiency.
"""


class RuleBasedExtractorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "schemas" / "CV_json_contract.json").open(encoding="utf-8") as f:
            cls.cv_contract = json.load(f)
        with (ROOT / "schemas" / "JD_json_contract.json").open(encoding="utf-8") as f:
            cls.jd_contract = json.load(f)

    def test_cv_extracts_contact_skills_and_experience(self):
        result = extract_cv_data(CV_SAMPLE, pages_processed=1)
        errors = validate_against_template(result, self.cv_contract)
        self.assertEqual(errors, [])
        self.assertEqual(result["personal_information"]["email"], "alex.johnson@example.com")
        self.assertTrue(any(x["name"] == "Python" for x in result["skills"]))
        self.assertTrue(result["work_experience"])
        self.assertEqual(result["work_experience"][0]["job_title"], "SOC Analyst Intern")
        self.assertEqual(result["education"][0]["institution"], "Cairo University")
        self.assertGreater(result["career_information"]["total_experience_years"], 0)

    def test_jd_extracts_required_and_preferred_skills(self):
        result = extract_jd_data(JD_SAMPLE)
        errors = validate_against_template(result, self.jd_contract)
        self.assertEqual(errors, [])
        self.assertEqual(result["experience_requirements"]["minimum_years"], 2)
        required_names = {x["name"] for x in result["skills"]["required"]}
        preferred_names = {x["name"] for x in result["skills"]["preferred"]}
        self.assertIn("Python", required_names)
        self.assertIn("Wazuh", preferred_names)
        self.assertEqual(result["job_information"]["job_title"], "SOC Analyst")

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            extract_cv_data("  ")
        with self.assertRaises(ValueError):
            extract_jd_data("  ")

    def test_missing_information_uses_nulls_and_empty_lists(self):
        result = extract_cv_data("Alex Johnson\nNo contact information")
        self.assertIsNone(result["personal_information"]["email"])
        self.assertEqual(result["work_experience"], [])
        self.assertEqual(result["education"], [])
        self.assertEqual(result["extraction_metadata"]["extraction_warnings"], [])

    def test_cv_does_not_promote_incidental_or_learning_mentions_to_skills(self):
        result = extract_cv_data(
            "Alex Johnson\nADDITIONAL INFORMATION\nCurrently learning Python; no experience with Java."
        )
        self.assertEqual(result["skills"], [])

    def test_jd_does_not_treat_summary_mentions_as_requirements(self):
        result = extract_jd_data("Analyst\nJOB SUMMARY\nPython is used by our engineering team.")
        self.assertEqual(result["skills"]["required"], [])
        self.assertEqual(result["skills"]["preferred"], [])

    def test_jd_long_form_sections_and_degrees_are_parsed_conservatively(self):
        text = "\n".join([
            "About the job", "Who we are", "About Stripe", "Stripe builds financial infrastructure.",
            "About The Team", "The security team investigates incidents.",
            "What you’ll do", "Lead incident investigations and document findings.",
            "Who you are", "We’re looking for candidates who meet the following requirements.",
            "Minimum Requirements", "5+ years of security experience.",
            "2+ years analyzing security events.",
            "B.S. or M.S. in Cyber Security, Data Analytics, or Computer Science.",
            "Preferred Qualifications", "Python experience is preferred.",
            "Hybrid work at Stripe", "This role may be remote.", "Pay and benefits",
            "The annual salary range is $100,000-$200,000.",
        ])
        result = extract_jd_data(text)
        self.assertIsNone(result["job_information"]["job_title"])
        self.assertEqual(result["job_information"]["company"], "Stripe")
        self.assertIsNone(result["job_information"]["seniority_level"])
        self.assertEqual(result["job_information"]["work_arrangement"], "Hybrid/remote")
        self.assertEqual(len(result["responsibilities"]), 1)
        self.assertEqual(result["experience_requirements"]["minimum_years"], 5)
        self.assertNotIn("salary", " ".join(result["experience_requirements"]["preferred_experience"]).casefold())
        education = result["education_requirements"]
        self.assertEqual(education["minimum_education_level"], "Bachelor's")
        self.assertEqual(education["required_degrees"], ["M.S", "B.S"])
        self.assertEqual(education["required_fields_of_study"], ["Cyber Security", "Data Analytics", "Computer Science"])
        self.assertNotIn("Associate", education["required_degrees"])
        self.assertEqual([x["name"] for x in result["skills"]["preferred"]], ["Python"])

    def test_cv_combined_project_and_education_headings(self):
        text = "\n".join([
            "Ali Ahmed Osman", "Egypt, Mansoura | +201117316422 | Email | LinkedIn | Github",
            "Professional Summary", "SOC analyst with security monitoring experience.",
            "Hands-on Security Projects", "Security Operations Home Lab",
            "• Used Wazuh and Sysmon to investigate alerts.",
            "Active Directory Security Lab", "• Used BloodHound to analyze attack paths.",
            "Education & Certification", "Mansoura University, Egypt", "B.Sc. Computer Science",
            "TryHackMe Security Analyst Level 1 (SAL1) - 2026: Practical training and certification.",
            "Technical Skills", "Network Security: TCP/IP, DNS, HTTP/HTTPS, Wireshark, Firewalls, IDS/IPS",
        ])
        result = extract_cv_data(text)
        self.assertEqual(result["professional_summary"], "SOC analyst with security monitoring experience.")
        self.assertEqual(len(result["projects"]), 2)
        self.assertEqual(result["education"][0]["institution"], "Mansoura University")
        self.assertEqual(result["education"][0]["field_of_study"], "Computer Science")
        self.assertEqual(result["personal_information"]["location"], "Mansoura, Egypt")
        self.assertTrue(any("SAL1" in item["name"] for item in result["certifications"]))
        self.assertTrue(any(item["name"] == "Sysmon" for item in result["skills"]))
        for skill in ("TCP/IP", "DNS", "HTTP/HTTPS", "Wireshark", "Firewall", "IDS/IPS"):
            self.assertTrue(any(item["name"] == skill for item in result["skills"]), skill)

    @unittest.skipUnless(
        (ROOT / "samples" / "my_cv.pdf").is_file()
        and (ROOT / "samples" / "JD.txt").is_file()
        and importlib.util.find_spec("pdfplumber") is not None,
        "The provided real-document samples or pdfplumber are unavailable",
    )
    def test_provided_real_documents_regression(self):
        result = extract_documents(
            ROOT / "samples" / "my_cv.pdf",
            (ROOT / "samples" / "JD.txt").read_text(encoding="utf-8"),
        )
        cv, jd = result["cv"], result["jd"]
        self.assertEqual(validate_against_template(cv, self.cv_contract), [])
        self.assertEqual(validate_against_template(jd, self.jd_contract), [])
        self.assertEqual(cv["personal_information"]["full_name"], "Ali Ahmed Osman")
        self.assertEqual(cv["personal_information"]["location"], "Mansoura, Egypt")
        self.assertIsNone(cv["personal_information"]["email"])
        self.assertIsNone(cv["personal_information"]["linkedin_url"])
        self.assertIsNone(cv["personal_information"]["github_url"])
        self.assertEqual(len(cv["projects"]), 2)
        self.assertTrue(all(project["responsibilities"] for project in cv["projects"]))
        self.assertTrue(all(project["description"] for project in cv["projects"]))
        self.assertEqual(cv["education"][0]["institution"], "Mansoura University")
        self.assertEqual(cv["education"][0]["field_of_study"], "Computer Science")
        self.assertTrue(any("SAL1" in item["name"] for item in cv["certifications"]))
        self.assertEqual(cv["certifications"][0]["issue_date"], "2026")
        self.assertFalse(cv["work_experience"])
        extracted_cv_skills = {item["name"] for item in cv["skills"]}
        expected_cv_skills = {
            "Security Monitoring", "Alert Triage", "Incident Investigation", "Threat Hunting",
            "Incident Documentation", "Wazuh", "Splunk", "Log Correlation", "Custom Detection Rules",
            "Detection Tuning", "IOC Analysis", "MITRE ATT&CK", "Attack Timeline Reconstruction",
            "Threat Intelligence Fundamentals", "Sysmon", "Windows Event Logs", "PowerShell Logging",
            "Windows", "Linux", "Active Directory", "TCP/IP", "DNS", "HTTP/HTTPS", "Wireshark",
            "Firewall", "IDS/IPS", "OpenVAS", "Nmap",
        }
        self.assertTrue(expected_cv_skills.issubset(extracted_cv_skills), expected_cv_skills - extracted_cv_skills)
        self.assertEqual(jd["job_information"]["company"], "Stripe")
        self.assertIsNone(jd["job_information"]["job_title"])
        self.assertIsNone(jd["job_information"]["seniority_level"])
        self.assertEqual(jd["job_information"]["work_arrangement"], "Hybrid/remote")
        self.assertEqual(jd["experience_requirements"]["minimum_years"], 5)
        self.assertTrue(any(line.startswith("2+ years") for line in jd["experience_requirements"]["required_experience"]))
        self.assertFalse(jd["certifications"]["required"])
        self.assertTrue(jd["certifications"]["preferred"])
        required_names = {item["name"] for item in jd["skills"]["required"]}
        preferred_names = {item["name"] for item in jd["skills"]["preferred"]}
        self.assertTrue({"Python", "SQL", "Go", "macOS", "AWS", "Microsoft Azure", "Google Cloud", "Splunk", "Microsoft Sentinel", "Chronicle", "Elastic"}.issubset(required_names))
        self.assertTrue({"Databricks", "Jupyter Notebook", "UEBA", "SOAR", "DLP", "Threat Hunting", "Threat Intelligence", "Data Privacy"}.issubset(preferred_names))
        self.assertTrue({"Chronicle", "Microsoft Sentinel", "Elastic", "Splunk"}.issubset(jd["technical_requirements"]["tools"]))
        self.assertTrue({"AWS", "Microsoft Azure", "Google Cloud", "macOS"}.issubset(jd["technical_requirements"]["platforms"]))
        self.assertTrue(all("who you are" not in item["task"].casefold() for item in jd["responsibilities"]))
        self.assertTrue(all("critical part" not in item["task"].casefold() for item in jd["responsibilities"]))
        self.assertFalse(any("salary" in line.casefold() or "benefit" in line.casefold()
                             for line in jd["additional_requirements"]["other_requirements"]))

    def test_onet_terms_load_and_match_from_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "software_skills.csv"
            path.write_text("Element Name,Hot Technology\nKubernetes,Y\n", encoding="utf-8")
            self.assertEqual(load_onet_terms(directory), ["Kubernetes"])
        self.assertEqual(find_onet_terms("Build tools with Kubernetes", ["Kubernetes"]), {"Kubernetes"})
        result = extract_cv_data("SKILLS\nKubernetes")
        self.assertTrue(any(skill["name"] == "Kubernetes" for skill in result["skills"]))

    def test_docx_text_extraction(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx is unavailable")
        document = Document()
        document.add_paragraph("Synthetic CV text")
        buffer = io.BytesIO()
        document.save(buffer)
        buffer.seek(0)
        buffer.name = "sample.docx"
        result = read_uploaded_document(buffer)
        self.assertIn("Synthetic CV text", result["text"])

    def test_pdf_text_extraction(self):
        try:
            from reportlab.pdfgen import canvas
            import pdfplumber  # noqa: F401
        except ImportError:
            self.skipTest("reportlab or pdfplumber is unavailable")
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.drawString(72, 720, "Synthetic PDF CV")
        pdf.save()
        buffer.seek(0)
        buffer.name = "sample.pdf"
        result = read_uploaded_document(buffer)
        self.assertIn("Synthetic PDF CV", result["text"])
        self.assertEqual(result["pages_processed"], 1)

    def test_combined_service_returns_both_contract_objects(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx is unavailable")
        document = Document()
        document.add_paragraph("Alex Johnson")
        document.add_paragraph("SKILLS")
        document.add_paragraph("Python")
        buffer = io.BytesIO()
        document.save(buffer)
        buffer.seek(0)
        buffer.name = "sample.docx"
        result = extract_documents(buffer, "Data Analyst\nREQUIREMENTS\n- Python required")
        self.assertEqual(set(result), {"cv", "jd"})
        self.assertEqual(validate_against_template(result["cv"], self.cv_contract), [])
        self.assertEqual(validate_against_template(result["jd"], self.jd_contract), [])

    def test_combined_service_coordinates_and_validates(self):
        document = {
            "text": "Alex Johnson\nSKILLS\nPython",
            "pages_processed": 1,
            "extraction_warnings": [],
            "filename": "synthetic.pdf",
        }
        with patch("utils.extraction_service.read_uploaded_document", return_value=document):
            result = extract_documents("synthetic.pdf", "Data Analyst\nREQUIREMENTS\n- Python required")
        self.assertEqual(validate_against_template(result["cv"], self.cv_contract), [])
        self.assertEqual(validate_against_template(result["jd"], self.jd_contract), [])

    def test_invalid_document_inputs(self):
        empty = io.BytesIO(b"")
        empty.name = "empty.docx"
        with self.assertRaises(ValueError):
            read_uploaded_document(empty)
        unsupported = io.BytesIO(b"text")
        unsupported.name = "resume.txt"
        with self.assertRaises(ValueError):
            read_uploaded_document(unsupported)

    def test_contract_validator_enforces_scalar_types(self):
        result = extract_cv_data(CV_SAMPLE, pages_processed=1)
        result["career_information"]["total_experience_years"] = "three"
        errors = validate_against_template(result, self.cv_contract)
        self.assertTrue(any("total_experience_years: expected number" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
