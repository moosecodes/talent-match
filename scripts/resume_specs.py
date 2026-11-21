"""Specs for the generated demo resumes beyond the 50 written by hand.

more_people() builds a fixed (seeded) list of fictional people: a name, level,
role, years of experience, location and a few traits for the resume writer.
Every person gets a first name and a last name that no one else uses, so no
two candidates can be confused.
"""

from __future__ import annotations

import random

FIRST_NAMES = """
Aiden Alana Alejandro Alexei Amelia Andrea Anika Asher Ayesha Bianca Bilal Brandon Brianna
Caleb Camila Cedric Chiara Cyrus Dalia Damian Deepak Delia Desmond Dmitri Ebony Eduardo
Eleanor Elijah Emeka Esther Farah Felix Fiona Gabriel Gemma Gideon Giulia Hamza Harper
Hector Ibrahim Imani Irene Ivan Jada Jamal Javier Jenna Joaquin Jorge Julian Kai Kalani
Karim Keisha Kenji Kiara Lars Layla Lena Leon Lorenzo Lucas Luis Mabel Malik Mariam Mateo
Miguel Mila Minh Nadia Naomi Nikhil Nora Obinna Oscar Owen Paloma Parisa Quentin Rafael
Rania Raul Reza Riya Rosa Ruth Sana Santiago Selena Seth Shreya Simone Soren Stella Tariq
Tessa Theo Valentina Vikram Xavier Yara Yasmin Yosef Zoe Abigail Arturo Beatriz Colin Dana
Erik Fernando Hugo Ines Jun Kofi Leah Mason Nathan Priscilla Rohan Sienna Tyrone Uma Vera
Wesley Ximena Yuki Zain Adaeze Bruno Carmen Diana Enzo Freya Gustavo Helen Isaac Jia Lukas
Monique Nikolai Olga Pedro Roxanne Sergio Tatiana Ulises Willa Yvonne Zoltan Anders Cormac
Dev Farid Gloria Hassan Ingrid Jasper Kateryna Lionel Marisol Nell Orlando Petra Rashid
""".split()

LAST_NAMES = """
Abbott Acosta Adler Agarwal Ahmadi Alvarez Andersen Arslan Asante Banerjee Barros Bauer
Bello Bergstrom Blackwood Bose Boyle Caldwell Castellano Chandra Chaudhry Coleman Contreras
Cruz Dang Das Delgado Dimitrov Doyle Duarte Ebrahimi Eriksen Esposito Farouk Ferreira Finch
Fleming Fontaine Gallo Ghosh Gomez Greer Gupta Hale Hamid Hartley Hayes Hoang Holloway
Ibarra Ikeda Jaramillo Jovanovic Kamau Kapoor Keller Khan Kowalczyk Kumar Lam Lambert
Lindgren Lowe Lozano Madsen Maldonado Marsh Matsumoto McCarthy Medina Moreau Murphy Nair
Nakamura Navarro Novotny Nwosu Ochoa Oduya Olsen Ortiz Pacheco Park Pereira Pham Popescu
Quintero Rao Reddy Reinholt Rios Rossi Ruiz Saeed Salazar Santos Sato Schmidt Sen Shah
Shapiro Sinclair Singh Sokolov Solis Stewart Suzuki Tan Tavares Thakur Tran Trujillo
Underwood Valdez Varga Vasquez Verma Volkov Wagner Ward Watanabe Webb Whitaker Wolfe Xu
Yamada Yilmaz Zamora Zielinski Zhou Abara Benitez Dunn Ekwueme Gill Iqbal Kaur Larkin
Mwangi Nyberg Okoro Pierce Qureshi Rahimi Sorensen Tiwari Ueda Vance Wilder Yoon Zeller
Brennan Castillo Draper Emerson Fujita Galloway Hendricks Ishikawa Jansen Kessler
""".split()

US_LOCATIONS = [
    "New York, NY", "San Francisco, CA", "Seattle, WA", "Austin, TX", "Boston, MA", "Chicago, IL",
    "Denver, CO", "Atlanta, GA", "Los Angeles, CA", "San Diego, CA", "Raleigh, NC", "Pittsburgh, PA",
    "Minneapolis, MN", "Phoenix, AZ", "Portland, OR", "Philadelphia, PA", "Nashville, TN",
    "Salt Lake City, UT", "Columbus, OH", "Dallas, TX", "Houston, TX", "Miami, FL", "Detroit, MI",
    "Baltimore, MD", "Sacramento, CA", "Madison, WI", "Kansas City, MO", "Charlotte, NC",
    "Remote (Boise, ID)", "Remote (Burlington, VT)", "Remote (Tucson, AZ)", "San Jose, CA",
]
ABROAD = [
    "Toronto, Canada", "London, UK", "Berlin, Germany", "Bangalore, India", "Lagos, Nigeria",
    "Sao Paulo, Brazil", "Manila, Philippines", "Mexico City, Mexico", "Warsaw, Poland", "Dublin, Ireland",
]

DOMAINS = [
    "fintech payments", "accounts payable automation", "medical imaging", "hospital operations",
    "commercial real estate", "e-commerce", "logistics and freight", "ad tech", "cybersecurity",
    "edtech", "insurance claims", "government services", "gaming", "energy and utilities",
    "biotech research", "retail", "media streaming", "legal tech", "travel booking", "HR software",
]

# category: (weight, roles, skills to draw from)
CATEGORIES = {
    "ai": (36, [
        "Machine Learning Engineer", "AI Engineer", "Data Scientist", "NLP Engineer",
        "Computer Vision Engineer", "MLOps Engineer", "Applied Scientist", "LLM Engineer",
        "Research Engineer", "Medical Imaging AI Engineer",
    ], [
        "PyTorch", "TensorFlow", "LangChain", "LangGraph", "retrieval-augmented generation",
        "vector databases", "Hugging Face Transformers", "MLflow", "AWS SageMaker", "GCP Vertex AI",
        "ONNX", "CUDA", "MONAI", "OpenCV", "LLM evaluation", "prompt engineering",
        "fine-tuning with LoRA", "AI agents", "spaCy", "XGBoost", "Kubeflow", "model monitoring",
    ]),
    "data": (18, ["Data Engineer", "Data Analyst", "Analytics Engineer", "BI Developer"], [
        "SQL", "Python", "Airflow", "dbt", "Snowflake", "BigQuery", "Spark", "Kafka", "Databricks",
        "Tableau", "Power BI", "Looker", "pandas", "data modeling",
    ]),
    "software": (28, [
        "Backend Engineer", "Full-Stack Developer", "Frontend Developer", "Mobile Developer",
        "DevOps Engineer", "Site Reliability Engineer", "Platform Engineer", "Embedded Software Engineer",
        "Security Engineer", "QA Automation Engineer", "Cloud Engineer",
    ], [
        "Python", "Go", "Java", "TypeScript", "React", "Node.js", "Kotlin", "Swift", "C++", "Rust",
        "PostgreSQL", "Redis", "Docker", "Kubernetes", "Terraform", "AWS", "Azure", "GCP",
        "GraphQL", "gRPC", "CI/CD", "Playwright",
    ]),
    "other": (18, [
        "Product Manager", "Technical Program Manager", "Solutions Architect", "IT Support Specialist",
        "Financial Analyst", "Radiology Technologist", "UX Designer", "Technical Writer",
        "Project Manager", "Accountant",
    ], [
        "stakeholder management", "roadmapping", "Jira", "Excel", "Figma", "SQL", "budgeting",
        "vendor management", "documentation", "Agile", "customer onboarding", "process improvement",
    ]),
}

TITLE = {
    "Junior": ["Junior {r}", "Associate {r}", "{r}", "{r} I"],
    "Mid": ["{r}", "{r} II", "{r}"],
    "Senior": ["Senior {r}", "Staff {r}", "Lead {r}", "Principal {r}", "Senior {r}"],
}

# (levels it fits, text). Some are red flags, some are strengths.
WRINKLES = [
    ({"Mid", "Senior"}, "Has a {months}-month employment gap ({reason}), visible in the dates."),
    ({"Mid", "Senior"}, "Changed employers every 12-18 months."),
    ({"Junior", "Mid"}, "Career changer who previously worked in {field}."),
    ({"Junior", "Mid", "Senior"}, "No college degree; self-taught."),
    ({"Senior"}, "Mostly people management in recent years; little hands-on work."),
    ({"Mid"}, "Held senior-sounding titles at very small startups."),
    ({"Junior", "Mid"}, "Strong academic record but little production experience."),
    ({"Mid", "Senior"}, "Freelance and contract work only for the last two years."),
    ({"Mid", "Senior"}, "Holds an active US security clearance."),
    ({"Mid", "Senior"}, "Maintainer of a well-known open-source library in their field."),
    ({"Junior", "Mid", "Senior"}, "Has published peer-reviewed research."),
    ({"Junior"}, "Recent coding bootcamp graduate."),
]
GAP_REASONS = ["family caregiving", "parental leave", "health recovery", "a startup of their own that failed", "travel"]
PRIOR_FIELDS = ["teaching", "nursing", "retail management", "the military", "hospitality", "accounting", "journalism"]
YEARS = {"Junior": [0.5, 1, 1, 1.5, 2, 2], "Mid": [3, 4, 4, 5, 5, 6, 7], "Senior": [8, 9, 10, 11, 12, 14, 16, 18]}


def more_people(taken: list[tuple], per_level: int = 50, seed: int = 2026) -> list[tuple]:
    """per_level people at each level, with names unused by `taken` or each other."""
    rng = random.Random(seed)
    used_first = {p[0].split()[0] for p in taken}
    used_last = {p[0].split(" ", 1)[1] for p in taken}
    firsts = [f for f in dict.fromkeys(FIRST_NAMES) if f not in used_first]
    lasts = [n for n in dict.fromkeys(LAST_NAMES) if n not in used_last]
    total = per_level * 3
    if len(firsts) < total or len(lasts) < total:
        raise SystemExit(f"Need {total} unused first and last names; have {len(firsts)} and {len(lasts)}.")
    rng.shuffle(firsts)
    rng.shuffle(lasts)

    cats = list(CATEGORIES)
    weights = [CATEGORIES[c][0] for c in cats]
    people = []
    for i in range(total):
        level = ["Junior", "Mid", "Senior"][i % 3]
        cat = rng.choices(cats, weights)[0]
        _, roles, skills = CATEGORIES[cat]
        role = rng.choice(TITLE[level]).format(r=rng.choice(roles))
        domain = rng.choice(DOMAINS)
        traits = [f"Industry: {domain}.", f"Skills may include (use only those that fit the role): {', '.join(rng.sample(skills, 5))}."]
        location = rng.choice(US_LOCATIONS)
        if rng.random() < 0.08:
            location = rng.choice(ABROAD)
            traits.append("Lives outside the US and would need visa sponsorship to work there.")
        if rng.random() < 0.35:
            text = rng.choice([w for lv, w in WRINKLES if level in lv])
            traits.append(text.format(months=rng.choice([6, 9, 12, 18]), reason=rng.choice(GAP_REASONS),
                                      field=rng.choice(PRIOR_FIELDS)))
        people.append((f"{firsts[i]} {lasts[i]}", level, role, rng.choice(YEARS[level]), location, " ".join(traits)))
    return people
