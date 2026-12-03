"""Which summary a catalog skill belongs to: a skill, a tool or a technology (TA4-75).

Every canonical skill in birdseye.skills_catalog is listed under exactly one kind:
  technology  languages, frameworks, libraries, databases, cloud platforms, operating systems
  tool        software a person uses to do the work, such as analysis, design or version control
  skill       an ability or method rather than a product

Only canonical names are listed here. Alternate spellings ("AWS", "MS Excel") are the
catalog's aliases: extraction already stores them as the canonical skill, so this module
adds no aliases of its own. Short ambiguous names such as "JS" stay out of the catalog on
purpose (see the note at the top of skills_catalog.py). This is separate from a skill's
`category` field, which skill_summary uses for its category totals.
"""

from birdseye.skills_catalog import SKILLS

SKILL = "skill"
TOOL = "tool"
TECHNOLOGY = "technology"
KINDS = (SKILL, TOOL, TECHNOLOGY)
KIND_LABELS = {SKILL: "Skills", TOOL: "Tools", TECHNOLOGY: "Technologies"}

SKILL_KINDS: dict[str, str] = {
    **dict.fromkeys(
        ("Python", "Java", "JavaScript", "TypeScript", "C++", "C#", ".NET", "SQL", "PostgreSQL",
         "MySQL", "SQLite", "MongoDB", "HTML", "CSS", "React", "Angular", "Vue.js", "Node.js",
         "Django", "Flask", "FastAPI", "Linux", "Amazon Web Services", "Microsoft Azure",
         "Google Cloud Platform", "pandas", "NumPy", "scikit-learn", "TensorFlow", "PyTorch"),
        TECHNOLOGY,
    ),
    **dict.fromkeys(("Git", "Docker", "Kubernetes", "Microsoft Excel", "Power BI", "Tableau"), TOOL),
    **dict.fromkeys(("Machine Learning", "Data Analysis", "Project Management", "Communication"), SKILL),
}


def kind_of(name: str) -> str | None:
    """The kind of a canonical skill name, or None if it has not been sorted yet."""
    return SKILL_KINDS.get(name)


def _normalize(term: str) -> str:
    """Normalize text the same way the skill catalog stores aliases."""
    return " ".join(term.casefold().split())


_CANONICAL = {_normalize(term): skill.name for skill in SKILLS for term in (skill.name, *skill.aliases)}


def canonical_name(term: str) -> str | None:
    """The catalog's canonical name for a name or alias ("aws" -> "Amazon Web Services").

    Uses the catalog's own aliases, ignoring letter case and extra spaces. Returns None
    for text that is not in the catalog, such as the deliberately excluded "JS".
    """
    return _CANONICAL.get(_normalize(term))
