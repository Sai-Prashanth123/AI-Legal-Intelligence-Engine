from database.postgres_client import PostgresClient
from models.data_models import LegalMetadata


def check_duplicate(filename: str) -> bool:
    """Check if a document with this filename already exists."""
    result = PostgresClient.execute(
        "SELECT document_id FROM documents WHERE filename = %s LIMIT 1",
        (filename,),
    )
    return bool(result)


def validate_metadata(metadata: LegalMetadata) -> tuple[bool, list[str]]:
    """Validate extracted metadata for completeness and consistency."""
    errors = []

    if not metadata.jurisdiction:
        errors.append("Missing jurisdiction")

    if not metadata.court_level:
        errors.append("Missing court level")

    if metadata.case_year and (metadata.case_year < 1900 or metadata.case_year > 2030):
        errors.append(f"Invalid case year: {metadata.case_year}")

    if metadata.authority_score is not None and not (0 <= metadata.authority_score <= 1):
        errors.append(f"Authority score out of range: {metadata.authority_score}")

    if metadata.severity_score is not None and not (0 <= metadata.severity_score <= 1):
        errors.append(f"Severity score out of range: {metadata.severity_score}")

    if metadata.fault_percentage is not None and not (0 <= metadata.fault_percentage <= 100):
        errors.append(f"Fault percentage out of range: {metadata.fault_percentage}")

    valid_court_levels = {
        "Supreme Court", "Appellate", "Trial Court",
        "Federal District", "Federal Circuit",
    }
    if metadata.court_level and metadata.court_level not in valid_court_levels:
        errors.append(f"Unknown court level: {metadata.court_level}")

    valid_negligence = {
        "Pure Comparative", "Modified Comparative 50%",
        "Modified Comparative 51%", "Contributory", "Strict Liability",
    }
    if metadata.negligence_regime and metadata.negligence_regime not in valid_negligence:
        errors.append(f"Unknown negligence regime: {metadata.negligence_regime}")

    return (len(errors) == 0, errors)
