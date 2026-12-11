"""Stage 3. Clean: fix formats and remove duplicate student IDs."""
from pipeline.base import PipelineStage


def clean_name(name):
    """'  dela CRUZ ' -> 'Dela Cruz' (trim spaces, fix capitals)."""
    words = str(name).strip().split()
    return " ".join(word.capitalize() for word in words)


class CleanStage(PipelineStage):
    name = "Clean"

    def run(self, records):
        if not isinstance(records, list):
            raise TypeError("CleanStage expects a list of rows")
        seen_ids = set()   # a set finds duplicates fast
        cleaned = []
        for row in records:
            student_id = str(row["student_id"]).strip().upper()
            if student_id in seen_ids:
                self.add_error(f"Duplicate student ID removed: {student_id}")
                continue
            seen_ids.add(student_id)
            new_row = dict(row)
            new_row["student_id"] = student_id
            new_row["last_name"] = clean_name(row["last_name"])
            new_row["first_name"] = clean_name(row["first_name"])
            new_row["section"] = str(row.get("section") or "").strip().upper()
            cleaned.append(new_row)
        return cleaned