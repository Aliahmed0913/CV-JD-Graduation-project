import json
from pathlib import Path

from utils.extraction_service import extract_documents

# Locate the input files
cv_path = Path("samples/my_cv.pdf")
jd_path = Path("samples/JD.txt")

# Read the job description
jd_text = jd_path.read_text(encoding="utf-8")

# Extract both JSON objects
results = extract_documents(cv_path, jd_text)

# Create output folder
output_dir = Path("outputs")
output_dir.mkdir(exist_ok=True)

# Save CV JSON
(output_dir / "cv_extracted.json").write_text(
    json.dumps(results["cv"], indent=2, ensure_ascii=False), encoding="utf-8"
)

# Save JD JSON
(output_dir / "jd_extracted.json").write_text(
    json.dumps(results["jd"], indent=2, ensure_ascii=False), encoding="utf-8"
)

print("Extraction completed successfully!")
print("CV JSON saved to outputs/cv_extracted.json")
print("JD JSON saved to outputs/jd_extracted.json")

print("\nCV JSON:")
print(json.dumps(results["cv"], indent=2, ensure_ascii=False))

print("\nJD JSON:")
print(json.dumps(results["jd"], indent=2, ensure_ascii=False))
