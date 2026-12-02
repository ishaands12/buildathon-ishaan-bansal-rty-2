"""Per-game notes on disk and fresh in-memory context per run."""

from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "state" / "notes"
CRITIC = ROOT / "prompts" / "critic.txt"
LESSONS_HEADING = "\n\n## Lessons\n"


@dataclass
class Memory:
    path: Path
    skill: str
    note: str
    lessons: list[str] = field(default_factory=list)
    rolling_summary: list = field(default_factory=list)

    @classmethod
    def load(cls, game_id, notes_dir=NOTES):
        skill = (ROOT / "skills" / f"game-{game_id}" / "SKILL.md").read_text(encoding="utf-8")
        path = Path(notes_dir) / f"{game_id}.md"
        content = path.read_text(encoding="utf-8").rstrip() if path.exists() else ""
        note, _, lessons_text = content.partition(LESSONS_HEADING)
        note = note.strip()
        if note.endswith("(empty)"):
            note = ""
        return cls(path, skill, note, lessons_text.splitlines())

    def save(self, note):
        self.note = note
        self._write()

    def add_lesson(self, lesson):
        self.lessons = [*self.lessons, "- " + lesson][-5:]
        self._write()

    def _write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as temp:
            suffix = LESSONS_HEADING + "\n".join(self.lessons) if self.lessons else ""
            temp.write(self.note + suffix + "\n")
            name = Path(temp.name)
        name.replace(self.path)
