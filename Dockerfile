# Rebuild the whole bundle: self-checks, install copy, format gate, ARM schemas.
# Exits non-zero if any stage fails, so a reviewer can treat the exit code as the verdict.
FROM python:3.11-slim

WORKDIR /w
COPY . /w

# No third-party packages: see requirements.txt. pdftotext/pypdf are optional and
# only needed when the *input material* is a PDF, not for this bundle to run.
CMD ["python3", "src/reproduce.py"]
