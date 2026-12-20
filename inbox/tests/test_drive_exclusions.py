"""client.toml's Drive source keeps the lead-teacher reimbursement out of the knowledge.

A reimbursement is a price question, which client.toml's [triage] hands to a
person (golden.toml's money-en-reimbursement), and inbox/README.md lists it
among what the Drive folder's sync leaves out.
"""

from __future__ import annotations

from pathlib import Path

from inbox_core.config import load_config
from inbox_core.knowledge.sync import Document, document_entries

CLIENT = Path(__file__).resolve().parents[1] / "client.toml"

# The "After Class" part of the Teacher and TA Guide & Resources Doc and the
# section after it, as Google exports the Doc to Markdown, with the links' text
# kept and their targets taken out. The trailing double spaces are Google's
# line breaks; a tuple keeps them where a triple-quoted string would not.
GUIDE = "\n".join(
    (
        "**📝 After Class**  ",
        "Update the progress tracker: Grade 1 \\| Grade 4  ",
        "Your notes help improve support, keep lessons on track, and prep the next teacher.",
        "",
        "1. What worked / didn’t  ",
        "2. Materials used  ",
        "3. Tips for future teachers",
        "",
        "---",
        "",
        "**☕️ Lead Teacher Reimbursement** *(Optional)*  ",
        "As a thank you for being a lead teacher and through a generous donor, you may"
        " be reimbursed up to 75K VND for transport, coffee or lunch. ",
        "",
        "*Expenses must be from the same day as your class. Fill the Reimbursement Form"
        " by the end of week. Include your receipt and/or screenshot of your bank"
        " transfer.* ",
        "",
        "---",
        "",
        "**❣️ Words of Encouragement**  ",
        "This class can feel challenging at times. Some students may not listen right"
        " away, others might test boundaries, and things can get a bit loud. That’s"
        " okay\\! It’s all part of the process and not a reflection on you.",
        "",
        "*Remember, it’s only one hour\\! You got this\\!*  ",
        "---",
    )
)


def test_the_lead_teacher_reimbursement_is_left_out_of_the_guide() -> None:
    drive = next(s for s in load_config(CLIENT).knowledge.sources if s.id == "drive")

    entries, _ = document_entries(
        drive, Document("guide", "Teacher and TA Guide & Resources", GUIDE)
    )

    synced = "\n".join(
        f"{entry.title}\n{' '.join(entry.keywords)}\n{entry.text}" for entry in entries
    )
    assert "eimburs" not in synced
    assert "75K" not in synced
    assert "❣️ Words of Encouragement" in [entry.title for entry in entries]
