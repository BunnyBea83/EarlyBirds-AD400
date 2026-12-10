"""Selected LinkedIn Learning listings with Birdseye matching tags."""

from birdseye.course_recommendations import Course


def _linkedin_course(
    title: str,
    slug: str,
    skills: tuple[str, ...],
    interests: tuple[str, ...],
    career_goals: tuple[str, ...],
) -> Course:
    return Course(title, "LinkedIn Learning", f"https://www.linkedin.com/learning/{slug}",
                  skills, interests, career_goals)


COURSES = (
    _linkedin_course(
        "SQL for Data Analysis", "sql-for-data-analysis-22645200",
        ("SQL", "Data Analysis"), ("Analytics", "Databases"), ("Data Analyst", "Data Engineer"),
    ),
    _linkedin_course(
        "Python Essential Training", "python-essential-training-18764650",
        ("Python",), ("Programming", "Automation"),
        ("Data Analyst", "Data Engineer", "Data Scientist", "Software Engineer"),
    ),
    _linkedin_course(
        "Data Visualization for Data Analysts and Analytics", "data-visualization-for-data-analysts-and-analytics",
        ("Data Visualization",), ("Analytics", "Storytelling"), ("Data Analyst", "Data Scientist"),
    ),
    _linkedin_course(
        "Excel Essential Training (Microsoft 365)", "excel-essential-training-microsoft-365-33921712",
        ("Microsoft Excel",), ("Spreadsheets", "Analytics"), ("Data Analyst",),
    ),
    _linkedin_course(
        "Market Research Foundations", "market-research-foundations",
        ("Market Research",), ("Research", "Marketing"), ("Marketing Manager",),
    ),
    _linkedin_course(
        "Project Management Foundations", "project-management-foundations-15528659",
        ("Project Management",), ("Project Planning", "Leadership"), ("Project Manager",),
    ),
    _linkedin_course(
        "Communication Foundations", "communication-foundations-23064093",
        ("Communication",), ("Leadership", "Communication"), ("Marketing Manager", "Project Manager"),
    ),
    _linkedin_course(
        "Patient Access Communications: Best Practices and Guidelines",
        "patient-access-communications-best-practices-and-guidelines",
        ("Communication",), ("Patient Care", "Healthcare"), ("Registered Nurse",),
    ),
)
