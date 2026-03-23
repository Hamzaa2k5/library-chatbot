import os
import sys
from datetime import timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.contrib.auth.models import User  # noqa: E402
from django.utils import timezone  # noqa: E402

from accounts.models import Profile  # noqa: E402
from catalog.models import Book, BookCopy, Branch, Subject  # noqa: E402
from circulation.models import Loan  # noqa: E402
from fines.models import Fine  # noqa: E402
from holds.models import Hold  # noqa: E402


def ensure_user(username, password, email, first_name, last_name, role):
    user, _ = User.objects.get_or_create(
        username=username,
        defaults={
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
        },
    )
    user.email = email
    user.first_name = first_name
    user.last_name = last_name
    user.is_staff = role in {Profile.Role.ADMIN, Profile.Role.LIBRARIAN}
    user.set_password(password)
    user.save(update_fields=["email", "first_name", "last_name", "is_staff", "password"])

    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = role
    profile.save(update_fields=["role"])
    return user


def ensure_subjects(book, subject_names):
    names = sorted({str(name or "").strip() for name in (subject_names or []) if str(name or "").strip()})
    if not names:
        return
    subject_objs = []
    for name in names:
        subject, _ = Subject.objects.get_or_create(name=name)
        subject_objs.append(subject)
    book.subjects.set(subject_objs)


def ensure_book_with_copy(
    *,
    title,
    author,
    isbn,
    barcode,
    status,
    branch,
    genre="",
    summary="",
    year=None,
    fmt="Book",
    publisher="",
    subjects=None,
):
    target_year = year or timezone.now().year
    book = None
    if isbn:
        existing = Book.objects.filter(isbn=isbn).order_by("id")
        if existing.exists():
            book = existing.first()
        else:
            book = Book.objects.create(
                isbn=isbn,
                title=title,
                author=author,
                format=fmt or "Book",
                year=target_year,
                genre=genre or "",
                summary=summary or "",
                publisher=publisher or "",
            )
    else:
        book, _ = Book.objects.get_or_create(
            title=title,
            author=author,
            defaults={
                "format": fmt or "Book",
                "year": target_year,
                "genre": genre or "",
                "summary": summary or "",
                "publisher": publisher or "",
            },
        )

    if (
        book.title != title
        or book.author != author
        or (book.format or "") != (fmt or "Book")
        or (book.genre or "") != (genre or "")
        or (book.summary or "") != (summary or "")
        or (book.publisher or "") != (publisher or "")
        or (book.year or None) != target_year
    ):
        book.title = title
        book.author = author
        book.format = fmt or "Book"
        book.genre = genre or ""
        book.summary = summary or ""
        book.publisher = publisher or ""
        book.year = target_year
        book.save(update_fields=["title", "author", "format", "genre", "summary", "publisher", "year", "updated_at"])
    ensure_subjects(book, subjects)

    copy, _ = BookCopy.objects.get_or_create(
        barcode=barcode,
        defaults={
            "book": book,
            "status": status,
            "branch": branch,
            "condition": "Good",
        },
    )
    copy.book = book
    copy.status = status
    copy.branch = branch
    copy.condition = "Good"
    copy.save(update_fields=["book", "status", "branch", "condition", "updated_at"])
    return book, copy


def _book_row(
    title,
    author,
    isbn,
    *,
    genre,
    subjects,
    summary,
    status=None,
    barcode=None,
    year=None,
):
    return {
        "title": title,
        "author": author,
        "isbn": isbn,
        "genre": genre,
        "subjects": subjects,
        "summary": summary,
        "status": status,
        "barcode": barcode,
        "year": year,
    }


def _build_demo_books():
    core = [
        _book_row(
            "Operating Systems Concepts",
            "Abraham Silberschatz",
            "9781119456339",
            genre="Computer Science",
            subjects=["Operating Systems", "Computer Science"],
            summary="Classic OS textbook covering processes, memory, storage, and scheduling.",
            barcode="DBX-OS-001",
        ),
        _book_row(
            "Database System Concepts",
            "Abraham Silberschatz",
            "9780073523323",
            genre="Computer Science",
            subjects=["Databases", "SQL", "Computer Science"],
            summary="Comprehensive database systems reference for relational and transaction concepts.",
            status=BookCopy.Status.LOANED,
            barcode="DBX-DB-001",
        ),
        _book_row(
            "Computer Networks",
            "Andrew S. Tanenbaum",
            "9780133594140",
            genre="Computer Science",
            subjects=["Networking", "Computer Science"],
            summary="Networking fundamentals from physical layer to applications and network design.",
            barcode="DBX-NET-001",
        ),
        _book_row(
            "Clean Code",
            "Robert C. Martin",
            "9780132350884",
            genre="Software Engineering",
            subjects=["Software Engineering", "Programming"],
            summary="Practical principles for writing maintainable, readable, and robust code.",
            barcode="DBX-CC-001",
        ),
        _book_row(
            "Design Patterns",
            "Erich Gamma",
            "9780201633610",
            genre="Software Engineering",
            subjects=["Software Engineering", "Design Patterns"],
            summary="Catalog of reusable object-oriented design patterns for common software problems.",
            barcode="DBX-DP-001",
        ),
        _book_row(
            "Introduction to Algorithms",
            "Thomas H. Cormen",
            "9780262046305",
            genre="Computer Science",
            subjects=["Algorithms", "Computer Science"],
            summary="Algorithm design and analysis reference used in advanced CS courses.",
            barcode="DBX-ALG-001",
        ),
        _book_row(
            "The Pragmatic Programmer",
            "Andrew Hunt",
            "9780135957059",
            genre="Software Engineering",
            subjects=["Programming", "Software Engineering"],
            summary="Hands-on software craftsmanship practices for real-world development teams.",
            barcode="DBX-PP-001",
        ),
        _book_row(
            "Computer Security",
            "William Stallings",
            "9780134794105",
            genre="Cybersecurity",
            subjects=["Cybersecurity", "Information Security"],
            summary="Core concepts in authentication, encryption, network defense, and secure systems.",
            barcode="DBX-SEC-001",
        ),
    ]

    diverse = [
        _book_row("Refactoring", "Martin Fowler", "9780134757599", genre="Software Engineering", subjects=["Software Engineering", "Programming"], summary="Improving existing code safely using proven refactoring patterns."),
        _book_row("Designing Data-Intensive Applications", "Martin Kleppmann", "9781449373320", genre="Data Engineering", subjects=["Databases", "Distributed Systems", "Backend"], summary="Data systems design for scalability, consistency, and reliability."),
        _book_row("Effective Java", "Joshua Bloch", "9780134685991", genre="Programming", subjects=["Java", "Programming"], summary="Best practices for robust, modern Java development."),
        _book_row("Python Crash Course", "Eric Matthes", "9781593279288", genre="Programming", subjects=["Python", "Programming"], summary="Project-based introduction to Python for practical development."),
        _book_row("Fluent Python", "Luciano Ramalho", "9781492056355", genre="Programming", subjects=["Python", "Programming"], summary="Advanced Python techniques for writing idiomatic and efficient code."),
        _book_row("Grokking Algorithms", "Aditya Y. Bhargava", "9781617292231", genre="Computer Science", subjects=["Algorithms", "Computer Science"], summary="Visual guide to algorithms, search, sorting, and graph techniques."),
        _book_row("Cracking the Coding Interview", "Gayle Laakmann McDowell", "9780984782864", genre="Career", subjects=["Algorithms", "Interview Prep"], summary="Interview question bank and strategies for software engineering roles."),
        _book_row("Head First Design Patterns", "Eric Freeman", "9781492078005", genre="Software Engineering", subjects=["Design Patterns", "Software Engineering"], summary="Accessible design patterns with practical examples and exercises."),
        _book_row("The Mythical Man-Month", "Frederick P. Brooks Jr.", "9780201835953", genre="Project Management", subjects=["Software Engineering", "Management"], summary="Foundational essays on software project planning and team dynamics."),
        _book_row("The Web Application Hacker's Handbook", "Dafydd Stuttard", "9781118026472", genre="Cybersecurity", subjects=["Cybersecurity", "Web Security"], summary="Hands-on penetration testing for modern web application security."),
        _book_row("Practical Malware Analysis", "Michael Sikorski", "9781593272906", genre="Cybersecurity", subjects=["Cybersecurity", "Malware Analysis"], summary="Static and dynamic malware analysis workflows for defenders."),
        _book_row("Hacking: The Art of Exploitation", "Jon Erickson", "9781593271442", genre="Cybersecurity", subjects=["Cybersecurity", "Systems"], summary="Low-level security concepts and exploitation fundamentals."),
        _book_row("Security Engineering", "Ross Anderson", "9781119642787", genre="Cybersecurity", subjects=["Cybersecurity", "Security Engineering"], summary="Designing secure systems with threat models and practical controls."),
        _book_row("Red Team Field Manual", "Ben Clark", "9781494295509", genre="Cybersecurity", subjects=["Cybersecurity", "Red Team"], summary="Quick-reference command and workflow guide for offensive security."),
        _book_row("Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow", "Aurelien Geron", "9781098125974", genre="Machine Learning", subjects=["Machine Learning", "AI", "Python"], summary="End-to-end practical machine learning workflows and model deployment."),
        _book_row("Deep Learning", "Ian Goodfellow", "9780262035613", genre="Machine Learning", subjects=["Deep Learning", "AI"], summary="Core deep learning theory and model architectures."),
        _book_row("Pattern Recognition and Machine Learning", "Christopher M. Bishop", "9780387310732", genre="Machine Learning", subjects=["Machine Learning", "Statistics"], summary="Probabilistic ML concepts for classification and inference."),
        _book_row("Artificial Intelligence: A Modern Approach", "Stuart Russell", "9780134610993", genre="AI", subjects=["AI", "Computer Science"], summary="Comprehensive AI text on search, planning, uncertainty, and learning."),
        _book_row("Natural Language Processing with Transformers", "Lewis Tunstall", "9781098103248", genre="AI", subjects=["NLP", "AI", "Machine Learning"], summary="Transformer-based NLP workflows from fine-tuning to serving."),
        _book_row("Data Science from Scratch", "Joel Grus", "9781492041139", genre="Data Science", subjects=["Data Science", "Python"], summary="Core data science concepts implemented from first principles."),
        _book_row("The Hundred-Page Machine Learning Book", "Andriy Burkov", "9781999579500", genre="Machine Learning", subjects=["Machine Learning", "AI"], summary="Compact conceptual guide to practical machine learning."),
        _book_row("Campbell Biology", "Lisa A. Urry", "9780134093413", genre="Science", subjects=["Biology", "Science"], summary="Foundational biology text covering evolution, genetics, and ecosystems."),
        _book_row("University Physics with Modern Physics", "Hugh D. Young", "9780135159552", genre="Science", subjects=["Physics", "Science"], summary="Physics fundamentals including mechanics, waves, and modern physics."),
        _book_row("Calculus: Early Transcendentals", "James Stewart", "9781285741550", genre="Mathematics", subjects=["Mathematics", "Calculus"], summary="Comprehensive calculus with applications and problem-solving focus."),
        _book_row("Linear Algebra and Its Applications", "David C. Lay", "9780321982384", genre="Mathematics", subjects=["Mathematics", "Linear Algebra"], summary="Linear algebra concepts and real-world applied methods."),
        _book_row("Organic Chemistry", "Paula Yurkanis Bruice", "9780134042282", genre="Science", subjects=["Chemistry", "Organic Chemistry"], summary="Organic chemistry principles, mechanisms, and synthesis pathways."),
        _book_row("A Brief History of Time", "Stephen Hawking", "9780553380163", genre="Science", subjects=["Physics", "Cosmology"], summary="Accessible exploration of cosmology, black holes, and time."),
        _book_row("The Gene", "Siddhartha Mukherjee", "9781476733524", genre="Science", subjects=["Biology", "Genetics"], summary="History of genetics and the modern science of heredity."),
        _book_row("Atomic Habits", "James Clear", "9780735211292", genre="Self Help", subjects=["Self Help", "Psychology"], summary="Habit formation framework using incremental behavior change."),
        _book_row("Deep Work", "Cal Newport", "9781455586691", genre="Self Help", subjects=["Productivity", "Self Help"], summary="Focus strategy and distraction control for high-value work."),
        _book_row("The Lean Startup", "Eric Ries", "9780307887894", genre="Business", subjects=["Business", "Entrepreneurship"], summary="Build-measure-learn framework for startup product development."),
        _book_row("Thinking, Fast and Slow", "Daniel Kahneman", "9780374533557", genre="Psychology", subjects=["Psychology", "Decision Making"], summary="Behavioral economics and dual-process decision making."),
        _book_row("Sapiens", "Yuval Noah Harari", "9780062316097", genre="History", subjects=["History", "Anthropology"], summary="Broad history of humankind from cognitive revolution to modern era."),
        _book_row("The Psychology of Money", "Morgan Housel", "9780857197689", genre="Finance", subjects=["Finance", "Psychology"], summary="Behavior-driven approach to saving, investing, and wealth decisions."),
        _book_row("The Intelligent Investor", "Benjamin Graham", "9780060555665", genre="Finance", subjects=["Finance", "Investing"], summary="Value investing principles and long-term portfolio discipline."),
        _book_row("The Hobbit", "J.R.R. Tolkien", "9780547928227", genre="Fantasy", subjects=["Fantasy", "Fiction"], summary="Classic fantasy adventure through Middle-earth."),
        _book_row("Dune", "Frank Herbert", "9780441172719", genre="Science Fiction", subjects=["Science Fiction", "Fiction"], summary="Political intrigue and survival on the desert world Arrakis."),
        _book_row("1984", "George Orwell", "9780451524935", genre="Dystopian", subjects=["Fiction", "Literature"], summary="Dystopian novel on surveillance and authoritarian control."),
        _book_row("To Kill a Mockingbird", "Harper Lee", "9780061120084", genre="Fiction", subjects=["Fiction", "Literature"], summary="Coming-of-age story about justice, empathy, and prejudice."),
        _book_row("The Silent Patient", "Alex Michaelides", "9781250301697", genre="Thriller", subjects=["Thriller", "Fiction"], summary="Psychological thriller centered on a silent murder suspect."),
        _book_row("The Da Vinci Code", "Dan Brown", "9780307474278", genre="Thriller", subjects=["Thriller", "Mystery", "Fiction"], summary="Symbolic puzzle thriller through European art and history."),
        _book_row("Angels & Demons", "Dan Brown", "9780743493468", genre="Thriller", subjects=["Thriller", "Mystery", "Fiction"], summary="Robert Langdon investigates an Illuminati plot targeting the Vatican."),
        _book_row("Gone Girl", "Gillian Flynn", "9780307588371", genre="Thriller", subjects=["Thriller", "Fiction"], summary="Dark suspense novel on marriage, media, and manipulation."),
        _book_row("Project Hail Mary", "Andy Weir", "9780593135204", genre="Science Fiction", subjects=["Science Fiction", "Fiction"], summary="High-stakes mission to save Earth through science and collaboration."),
        _book_row("The Martian", "Andy Weir", "9780553418026", genre="Science Fiction", subjects=["Science Fiction", "Fiction"], summary="Engineer stranded on Mars survives using science and resilience."),
        _book_row("The Name of the Wind", "Patrick Rothfuss", "9780756404741", genre="Fantasy", subjects=["Fantasy", "Fiction"], summary="Epic fantasy memoir of a legendary magician and musician."),
        _book_row("The Girl with the Dragon Tattoo", "Stieg Larsson", "9780307949486", genre="Mystery", subjects=["Mystery", "Thriller", "Fiction"], summary="Investigative mystery with financial crime and family secrets."),
        _book_row("Educated", "Tara Westover", "9780399590504", genre="Memoir", subjects=["Biography", "Memoir", "Non Fiction"], summary="Memoir of self-education and personal transformation."),
        _book_row("Becoming", "Michelle Obama", "9781524763138", genre="Memoir", subjects=["Biography", "Memoir", "Non Fiction"], summary="Personal memoir on growth, leadership, and public service."),
        _book_row("Steve Jobs", "Walter Isaacson", "9781451648539", genre="Biography", subjects=["Biography", "Technology", "Non Fiction"], summary="Biography of Apple co-founder Steve Jobs."),
        _book_row("Guns, Germs, and Steel", "Jared Diamond", "9780393317558", genre="History", subjects=["History", "Non Fiction"], summary="Macro-history of geographic and societal development."),
        _book_row("Long Walk to Freedom", "Nelson Mandela", "9780349106533", genre="Biography", subjects=["Biography", "History", "Non Fiction"], summary="Autobiography chronicling South Africa's anti-apartheid struggle."),
        _book_row("Man's Search for Meaning", "Viktor E. Frankl", "9780807014271", genre="Psychology", subjects=["Psychology", "Philosophy", "Non Fiction"], summary="Meaning-centered perspective from experiences in concentration camps."),
        _book_row("Meditations", "Marcus Aurelius", "9780812968255", genre="Philosophy", subjects=["Philosophy", "Stoicism", "Non Fiction"], summary="Stoic reflections on discipline, virtue, and leadership."),
        _book_row("The Art of War", "Sun Tzu", "9781599869773", genre="Philosophy", subjects=["Strategy", "Philosophy", "Non Fiction"], summary="Strategic principles for planning, leadership, and conflict."),
        _book_row("Influence: The Psychology of Persuasion", "Robert B. Cialdini", "9780061241895", genre="Psychology", subjects=["Psychology", "Business", "Non Fiction"], summary="Principles of persuasion and behavioral influence in decision making."),
        _book_row("A Wrinkle in Time", "Madeleine L'Engle", "9780312367541", genre="Kids Science Fiction", subjects=["Children", "Science Fiction", "Fiction"], summary="Children's science fiction adventure across space and time."),
        _book_row("The Giver", "Lois Lowry", "9780544336261", genre="Young Adult", subjects=["Young Adult", "Dystopian", "Fiction"], summary="YA dystopian novel about memory, control, and individuality."),
        _book_row("Harry Potter and the Sorcerer's Stone", "J.K. Rowling", "9780590353427", genre="Children Fantasy", subjects=["Children", "Fantasy", "Fiction"], summary="Children's fantasy novel introducing Hogwarts and wizarding adventures."),
        _book_row("The Cat in the Hat", "Dr. Seuss", "9780394800013", genre="Children Literature", subjects=["Children", "Literature", "Fiction"], summary="Classic children's book with playful language and rhyme."),
        _book_row("The Feynman Lectures on Physics", "Richard P. Feynman", "9780465023820", genre="Theoretical Physics", subjects=["Physics", "Theoretical Physics", "Science"], summary="Foundational lectures covering key theoretical and conceptual physics topics."),
        _book_row("A First Course in General Relativity", "Bernard Schutz", "9780521887052", genre="Theoretical Physics", subjects=["Physics", "Relativity", "Science"], summary="Introduction to relativity and spacetime geometry."),
        _book_row("The Elements of Statistical Learning", "Trevor Hastie", "9780387848570", genre="Statistics", subjects=["Statistics", "Machine Learning", "Data Science"], summary="Statistical learning methods and theory for predictive modeling."),
        _book_row("Principles of Econometrics", "R. Carter Hill", "9781118472538", genre="Econometrics", subjects=["Economics", "Statistics", "Data Analysis"], summary="Econometric methods for causal inference and economic modeling."),
        _book_row("Principles of Economics", "N. Gregory Mankiw", "9781305585126", genre="Economics", subjects=["Economics", "Finance", "Non Fiction"], summary="Comprehensive introduction to microeconomics and macroeconomics fundamentals."),
        _book_row("Options, Futures, and Other Derivatives", "John C. Hull", "9780134472089", genre="Finance", subjects=["Finance", "Derivatives", "Quantitative"], summary="Theory and practice of derivatives pricing, risk, and portfolio hedging."),
        _book_row("Principles of Corporate Finance", "Richard A. Brealey", "9781260565553", genre="Finance", subjects=["Finance", "Corporate Finance", "Business"], summary="Corporate finance framework for investment, funding, and valuation decisions."),
        _book_row("Law for Business Students", "Alix Adams", "9781292255101", genre="Law", subjects=["Law", "Business", "Non Fiction"], summary="Business law principles including contracts, liability, and governance."),
        _book_row("Guyton and Hall Textbook of Medical Physiology", "John E. Hall", "9780323597128", genre="Medicine", subjects=["Medicine", "Physiology", "Science"], summary="Core medical physiology textbook for healthcare and life sciences."),
        _book_row("Robbins and Cotran Pathologic Basis of Disease", "Vinay Kumar", "9780323531139", genre="Medicine", subjects=["Medicine", "Pathology", "Science"], summary="Pathology reference covering mechanisms and clinical relevance of disease."),
        _book_row("The Design of Everyday Things", "Don Norman", "9780465050659", genre="Design", subjects=["Design", "Human Factors", "Non Fiction"], summary="User-centered design principles for products and interfaces."),
        _book_row("Ways of Seeing", "John Berger", "9780140135152", genre="Art", subjects=["Art", "Visual Culture", "Non Fiction"], summary="Foundational essays on visual interpretation and media literacy."),
        _book_row("Silent Spring", "Rachel Carson", "9780618249060", genre="Environmental Science", subjects=["Environmental Science", "Ecology", "Non Fiction"], summary="Influential environmental science work on ecosystems and pesticide impact."),
        _book_row("The Sixth Extinction", "Elizabeth Kolbert", "9780805092998", genre="Environmental Science", subjects=["Environmental Science", "Climate", "Non Fiction"], summary="Modern account of biodiversity loss and human-driven ecological change."),
        _book_row("The Holy Quran (Translation)", "M.A.S. Abdel Haleem", "9780199535958", genre="Religion", subjects=["Religion", "Islamic Studies", "Non Fiction"], summary="Widely used English translation for religious and comparative studies."),
        _book_row("The Bible (NRSV)", "National Council of Churches", "9780310902362", genre="Religion", subjects=["Religion", "Christian Studies", "Non Fiction"], summary="Standard English Bible translation used in academic and religious contexts."),
        _book_row("Leaves of Grass", "Walt Whitman", "9780140421996", genre="Poetry", subjects=["Poetry", "Literature", "Fiction"], summary="Landmark poetry collection celebrating identity, democracy, and nature."),
        _book_row("The Waste Land and Other Poems", "T.S. Eliot", "9780156948708", genre="Poetry", subjects=["Poetry", "Literature", "Fiction"], summary="Modernist poetry collection with layered symbolic and cultural references."),
    ]

    extended = [
        _book_row("Clean Architecture", "Robert C. Martin", "9780134494166", genre="Software Engineering", subjects=["Software Engineering", "Architecture"], summary="Principles for building maintainable software architecture and boundaries."),
        _book_row("Domain-Driven Design", "Eric Evans", "9780321125217", genre="Software Engineering", subjects=["Software Engineering", "Architecture"], summary="Model-driven design approach for complex business software systems."),
        _book_row("The Phoenix Project", "Gene Kim", "9780988262591", genre="IT Operations", subjects=["DevOps", "Operations", "Software Engineering"], summary="Novel-style introduction to flow, reliability, and DevOps practices."),
        _book_row("Site Reliability Engineering", "Betsy Beyer", "9781491929124", genre="Cloud Engineering", subjects=["SRE", "Cloud", "Operations"], summary="Google SRE handbook on reliability, incident response, and service design."),
        _book_row("Kubernetes: Up and Running", "Kelsey Hightower", "9781492046530", genre="Cloud Engineering", subjects=["Kubernetes", "Cloud", "DevOps"], summary="Practical guide for container orchestration and production deployments."),
        _book_row("Computer Organization and Design", "David A. Patterson", "9780128201091", genre="Computer Science", subjects=["Computer Architecture", "Computer Science"], summary="Hardware/software interface fundamentals with modern architecture examples."),
        _book_row("Compilers: Principles, Techniques, and Tools", "Alfred V. Aho", "9780321486813", genre="Computer Science", subjects=["Compilers", "Programming Languages"], summary="Compiler design from lexical analysis to code generation."),
        _book_row("Introduction to the Theory of Computation", "Michael Sipser", "9781133187790", genre="Computer Science", subjects=["Theory of Computation", "Mathematics"], summary="Formal languages, automata, and computational complexity foundations."),
        _book_row("The C Programming Language", "Brian W. Kernighan", "9780131103627", genre="Programming", subjects=["C", "Programming"], summary="Classic reference to C programming language syntax and best practices."),
        _book_row("Structure and Interpretation of Computer Programs", "Harold Abelson", "9780262510875", genre="Computer Science", subjects=["Computer Science", "Programming Languages"], summary="Conceptual approach to programming using abstraction and metalinguistic thinking."),
        _book_row("Discrete Mathematics and Its Applications", "Kenneth H. Rosen", "9780073383095", genre="Mathematics", subjects=["Discrete Math", "Computer Science"], summary="Combinatorics, logic, graphs, and proof techniques for computing."),
        _book_row("Introduction to Statistical Learning", "Gareth James", "9781461471370", genre="Statistics", subjects=["Statistics", "Machine Learning"], summary="Accessible introduction to statistical learning methods and model evaluation."),
        _book_row("Reinforcement Learning: An Introduction", "Richard S. Sutton", "9780262039246", genre="Machine Learning", subjects=["Machine Learning", "Reinforcement Learning"], summary="Fundamentals of agents, rewards, exploration, and temporal-difference methods."),
        _book_row("Bayesian Data Analysis", "Andrew Gelman", "9781439840955", genre="Statistics", subjects=["Statistics", "Bayesian Inference"], summary="Comprehensive guide to Bayesian modeling and applied inference."),
        _book_row("Astrophysics for People in a Hurry", "Neil deGrasse Tyson", "9780393609394", genre="Science", subjects=["Physics", "Astronomy", "Science"], summary="Short and readable overview of astrophysics and the universe."),
        _book_row("Cosmos", "Carl Sagan", "9780345331359", genre="Science", subjects=["Astronomy", "Science"], summary="Popular science classic exploring cosmic evolution and human discovery."),
        _book_row("The Selfish Gene", "Richard Dawkins", "9780198788607", genre="Science", subjects=["Biology", "Evolution", "Science"], summary="Gene-centered view of evolution and selection theory."),
        _book_row("The Emperor of All Maladies", "Siddhartha Mukherjee", "9781439170915", genre="Medicine", subjects=["Medicine", "Oncology", "Non Fiction"], summary="Biography of cancer science, treatment history, and medical progress."),
        _book_row("Why Nations Fail", "Daron Acemoglu", "9780307719225", genre="Economics", subjects=["Economics", "Political Economy", "Non Fiction"], summary="Institutions-focused explanation for long-term economic growth differences."),
        _book_row("Freakonomics", "Steven D. Levitt", "9780060731335", genre="Economics", subjects=["Economics", "Behavioral Science", "Non Fiction"], summary="Economic reasoning applied to everyday social questions."),
        _book_row("The Black Swan", "Nassim Nicholas Taleb", "9780812973815", genre="Finance", subjects=["Finance", "Risk", "Non Fiction"], summary="Impact of rare events on markets, decisions, and forecasting."),
        _book_row("The Little Book of Common Sense Investing", "John C. Bogle", "9781119404507", genre="Finance", subjects=["Finance", "Investing", "Non Fiction"], summary="Simple indexing strategy for long-term portfolio growth."),
        _book_row("Principles", "Ray Dalio", "9781501124020", genre="Business", subjects=["Business", "Leadership", "Non Fiction"], summary="Decision principles and management frameworks from investment practice."),
        _book_row("Zero to One", "Peter Thiel", "9780804139298", genre="Business", subjects=["Business", "Entrepreneurship", "Non Fiction"], summary="Startup strategy focused on building unique value and monopoly advantage."),
        _book_row("The 7 Habits of Highly Effective People", "Stephen R. Covey", "9781982137274", genre="Self Help", subjects=["Self Help", "Leadership", "Non Fiction"], summary="Habit-based framework for personal effectiveness and leadership."),
        _book_row("Thinking in Systems", "Donella H. Meadows", "9781603580557", genre="Systems Thinking", subjects=["Systems", "Decision Making", "Non Fiction"], summary="Practical introduction to systems behavior, leverage points, and feedback loops."),
        _book_row("Pride and Prejudice", "Jane Austen", "9780141439518", genre="Fiction", subjects=["Fiction", "Literature"], summary="Classic novel on social expectations, family, and personal growth."),
        _book_row("The Great Gatsby", "F. Scott Fitzgerald", "9780743273565", genre="Fiction", subjects=["Fiction", "Literature"], summary="American classic about aspiration, illusion, and social class."),
        _book_row("Brave New World", "Aldous Huxley", "9780060850524", genre="Dystopian", subjects=["Fiction", "Dystopian", "Literature"], summary="Dystopian critique of control, pleasure, and engineered society."),
        _book_row("Fahrenheit 451", "Ray Bradbury", "9781451673319", genre="Dystopian", subjects=["Fiction", "Dystopian", "Literature"], summary="Novel on censorship, conformity, and the value of critical thought."),
        _book_row("Crime and Punishment", "Fyodor Dostoevsky", "9780143058144", genre="Fiction", subjects=["Fiction", "Literature"], summary="Psychological novel on guilt, morality, and redemption."),
        _book_row("The Alchemist", "Paulo Coelho", "9780062315007", genre="Fiction", subjects=["Fiction", "Philosophy"], summary="Allegorical journey about purpose, resilience, and personal legend."),
    ]

    long_summary_overrides = {
        "Angels & Demons": "A fast-paced thriller where symbologist Robert Langdon races from CERN to Rome after evidence points to a revived Illuminati plot targeting Vatican City. The story blends religious history, scientific symbolism, and high-stakes clues as time-sensitive threats unfold across major Roman landmarks.",
        "The Martian": "After a mission accident leaves Mark Watney stranded on Mars, he uses engineering, botany, and relentless problem-solving to stay alive. The novel mixes survival tension with realistic science, communication delays, and a rescue effort coordinated across Earth and space agencies.",
        "Dune": "Set on the desert planet Arrakis, this epic science fiction novel follows political conflict around spice production, imperial power, and survival in a hostile ecosystem. It explores prophecy, ecology, leadership, and long-term strategy through interlocking family and faction struggles.",
        "1984": "A dystopian narrative about surveillance, propaganda, and authoritarian control, centered on Winston Smith's quiet rebellion against the Party. The novel examines censorship, manipulated truth, and psychological coercion through concepts like doublethink and perpetual war.",
        "Thinking, Fast and Slow": "Daniel Kahneman explains two systems of thought: fast intuition and slow reasoning. Through cognitive bias experiments and behavioral economics examples, the book shows how judgment errors affect risk decisions, policy choices, and everyday personal finance behavior.",
        "Atomic Habits": "James Clear presents a practical behavior-change framework built on tiny daily improvements, identity-based routines, and environment design. The book details cues, cravings, responses, and rewards, with actionable methods for habit tracking, consistency, and long-term outcomes.",
        "Organic Chemistry": "A foundational chemistry text covering molecular structure, reaction mechanisms, synthesis planning, and stereochemistry. It emphasizes mechanism-driven reasoning, functional group transformations, and laboratory-style problem solving relevant to medicine, biology, and materials science.",
        "The Feynman Lectures on Physics": "A broad conceptual and mathematical tour through mechanics, electromagnetism, thermodynamics, and quantum ideas by Richard Feynman. The lectures focus on first principles, physical intuition, and elegant explanations of complex phenomena in theoretical and applied physics.",
        "A First Course in General Relativity": "An accessible introduction to spacetime geometry, tensors, and Einstein's gravitational framework. The text connects mathematics to physical interpretation, including curvature, black holes, and cosmological models used in modern astrophysics.",
        "Campbell Biology": "A comprehensive biology reference spanning cell structure, genetics, evolution, ecology, and organismal systems. It integrates experimental methods, visual explanations, and real-world biological applications from molecular pathways to ecosystem dynamics.",
        "Calculus: Early Transcendentals": "A detailed calculus resource focused on limits, derivatives, integrals, and multivariable methods with strong applications. The book emphasizes conceptual understanding, computational fluency, and modeling for engineering, physics, and economics problems.",
        "Law for Business Students": "Introduces legal reasoning for business contexts, including contracts, torts, corporate governance, and regulatory compliance. Case-driven explanations show how legal risk, liability, and ethical responsibilities shape commercial decision-making.",
        "Options, Futures, and Other Derivatives": "A quantitative finance text on derivatives pricing, hedging, and risk management, including options, futures, swaps, and portfolio strategies. It combines mathematical models with practical market usage and scenario-based valuation decisions.",
        "Principles of Economics": "A full-spectrum introduction to microeconomics and macroeconomics, covering incentives, market structures, inflation, unemployment, and fiscal-monetary policy. It frames economic reasoning around trade-offs, efficiency, welfare, and long-run growth.",
        "Guyton and Hall Textbook of Medical Physiology": "Core medical physiology coverage of cardiovascular, renal, respiratory, endocrine, and neural systems with clinical context. The book links mechanisms to disease states and diagnostic reasoning used in medicine and allied health programs.",
        "The Design of Everyday Things": "Don Norman explains user-centered design through affordances, feedback, constraints, and error prevention. Practical examples show how interface and product decisions influence usability, safety, and human behavior in daily life.",
        "Silent Spring": "A landmark environmental science work documenting ecological harm from uncontrolled pesticide use. It connects field evidence, systems thinking, and policy implications for biodiversity, public health, and responsible environmental stewardship.",
        "Influence: The Psychology of Persuasion": "Cialdini outlines persuasion principles like reciprocity, authority, scarcity, commitment, and social proof. The book explains how influence works in marketing, negotiation, and everyday interactions, while highlighting defenses against manipulation.",
        "Man's Search for Meaning": "Viktor Frankl combines personal history with existential psychology, arguing that meaning can sustain resilience under extreme hardship. The book introduces logotherapy and explores responsibility, purpose, and dignity in difficult conditions.",
        "Meditations": "A collection of Stoic reflections by Marcus Aurelius on discipline, humility, duty, and emotional regulation. The text emphasizes practical ethics, self-governance, and perspective for leadership and personal conduct.",
        "The Holy Quran (Translation)": "An academic-friendly English translation used in religion and comparative studies, covering themes of ethics, law, social responsibility, spirituality, and accountability. It is frequently referenced in courses discussing theology, language, and cultural history.",
        "The Waste Land and Other Poems": "A modernist poetry collection known for dense literary allusion, fragmented voice, and post-war cultural critique. It is a key text in English literature for close reading, symbolism, and intertextual analysis.",
    }

    rows = core + diverse + extended
    for row in rows:
        override = long_summary_overrides.get(row["title"])
        if override:
            row["summary"] = override

    for index, row in enumerate(rows, start=1):
        if not row.get("barcode"):
            row["barcode"] = f"DBX-DV-{index:03d}"
        if row.get("status") is None:
            if index % 17 == 0:
                row["status"] = BookCopy.Status.IN_TRANSIT
            elif index % 11 == 0:
                row["status"] = BookCopy.Status.LOANED
            else:
                row["status"] = BookCopy.Status.ON_SHELF
    return rows


def ensure_open_loan(user, copy, due_days):
    due_date = timezone.now() + timedelta(days=due_days)
    loan = Loan.objects.filter(user=user, copy=copy, returned_at__isnull=True).order_by("-id").first()
    if loan is None:
        loan = Loan.objects.create(user=user, copy=copy, due_date=due_date)
    loan.due_date = due_date
    loan.returned_at = None
    loan.save(update_fields=["due_date", "returned_at"])
    return loan


def ensure_hold(user, book, status):
    hold, _ = Hold.objects.get_or_create(
        user=user,
        book=book,
        defaults={"status": status},
    )
    hold.status = status
    hold.save(update_fields=["status"])
    return hold


def ensure_fine(user, amount, reason, loan=None):
    fine, _ = Fine.objects.get_or_create(
        user=user,
        amount=amount,
        reason=reason,
        paid=False,
        waived=False,
        defaults={"loan": loan},
    )
    fine.loan = loan
    fine.paid = False
    fine.waived = False
    fine.save(update_fields=["loan", "paid", "waived"])
    return fine


def main():
    branch, _ = Branch.objects.get_or_create(name="Dubai Main Branch")
    demo_portal_password = os.getenv("DEMO_PORTAL_PASSWORD", "Apply@2024")

    demo_portal_user = ensure_user(
        username=os.getenv("DEMO_PORTAL_USERNAME", "21749892"),
        password=demo_portal_password,
        email=os.getenv("DEMO_PORTAL_EMAIL", "21749892@student.curtin.edu.au"),
        first_name="Arham",
        last_name="Demo",
        role=Profile.Role.ADMIN,
    )

    admin = ensure_user(
        username=os.getenv("DEMO_ADMIN_USERNAME", "admin_frontend_live"),
        password=os.getenv("DEMO_ADMIN_PASSWORD", "AdminPass123"),
        email=os.getenv("DEMO_ADMIN_EMAIL", "admin_frontend_live@example.com"),
        first_name="Admin",
        last_name="Live",
        role=Profile.Role.ADMIN,
    )

    librarian = ensure_user(
        username=os.getenv("DEMO_LIBRARIAN_USERNAME", "librarian_frontend_live"),
        password=os.getenv("DEMO_LIBRARIAN_PASSWORD", "LibrarianPass123"),
        email=os.getenv("DEMO_LIBRARIAN_EMAIL", "librarian_frontend_live@example.com"),
        first_name="Library",
        last_name="Staff",
        role=Profile.Role.LIBRARIAN,
    )

    student = ensure_user(
        username=os.getenv("DEMO_STUDENT_USERNAME", "21887064"),
        password=os.getenv("DEMO_STUDENT_PASSWORD", "StudentPass123"),
        email=os.getenv("DEMO_STUDENT_EMAIL", "student21887064@example.com"),
        first_name="Shrey",
        last_name="Soral",
        role=Profile.Role.STUDENT,
    )

    demo_books = _build_demo_books()
    seeded_by_title = {}
    for row in demo_books:
        book, copy = ensure_book_with_copy(
            title=row["title"],
            author=row["author"],
            isbn=row["isbn"],
            barcode=row["barcode"],
            status=row["status"],
            branch=branch,
            genre=row.get("genre", ""),
            summary=row.get("summary", ""),
            year=row.get("year"),
            subjects=row.get("subjects") or [],
        )
        seeded_by_title[book.title] = (book, copy)

    copy_available = seeded_by_title["Operating Systems Concepts"][1]
    book_loaned, copy_loaned = seeded_by_title["Database System Concepts"]
    book_hold = seeded_by_title["Computer Networks"][0]

    open_loan = ensure_open_loan(student, copy_loaned, due_days=-2)
    ensure_hold(student, book_hold, Hold.Status.QUEUED)
    ensure_fine(student, amount="15.00", reason="OVERDUE", loan=open_loan)

    copy_available.status = BookCopy.Status.ON_SHELF
    copy_available.save(update_fields=["status", "updated_at"])

    print("Demo seed complete")
    print(f"Books seeded/updated this run: {len(demo_books)}")
    print(f"Total books in DB: {Book.objects.count()}")
    print(f"Total book copies in DB: {BookCopy.objects.count()}")
    print(f"Total subjects in DB: {Subject.objects.count()}")
    print(f"Portal demo login: {demo_portal_user.email} / {demo_portal_password}")
    print(f"Admin: {admin.username} / AdminPass123")
    print(f"Librarian: {librarian.username} / LibrarianPass123")
    print(f"Student: {student.username} / StudentPass123")


if __name__ == "__main__":
    main()
