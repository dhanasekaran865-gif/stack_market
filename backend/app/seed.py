from __future__ import annotations

from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import get_settings
from app.models import Admin, AuditLog, Category, EventSettings, Group, Product, Team, Transaction

# Exact 8 categories and all products specified in the Master Development Prompt
CATEGORY_CATALOG: List[Dict] = [
    {
        "code": "STACK-01",
        "sequence_number": 1,
        "name": "AI Coding Helper",
        "description": "AI-powered coding assistants and autonomous development copilots.",
        "base_price": 50,
        "products": [
            ("Claude", "Anthropic's flagship reasoning assistant for architecture, debugging, and refactoring."),
            ("Gemini", "Google's multimodal AI model built for long-context codebases and rapid iteration."),
            ("GPT", "OpenAI's versatile coding and problem-solving intelligence suite."),
            ("Copilot", "Inline IDE autocomplete and chat assistant deeply integrated with Git workflows."),
            ("DeepSeek", "High-efficiency open-weights coding and algorithmic reasoning model."),
            ("Hugging Face Chat", "Open-source model playground with community-hosted coding models."),
            ("OpenRouter Model", "Unified gateway access to dozens of frontier and open coding models."),
        ],
    },
    {
        "code": "STACK-02",
        "sequence_number": 2,
        "name": "AI API Provider",
        "description": "Production LLM inference APIs powering intelligent features in your build.",
        "base_price": 40,
        "products": [
            ("Gemini API", "Fast multimodal inference with generous context windows and structured outputs."),
            ("OpenAI API", "Industry-standard API for GPT models, embeddings, voice, and vision."),
            ("Anthropic API", "High-reliability Claude endpoints tailored for agentic and code tasks."),
            ("Groq API", "Ultra-low-latency LPU inference for real-time conversational experiences."),
            ("DeepSeek API", "Cost-effective reasoning and coding inference API."),
            ("Qwen API", "Multilingual and strong coding/math APIs from Alibaba's Qwen family."),
            ("Mistral API", "Lightweight European frontier APIs with fast function calling."),
            ("OpenRouter APIs", "Single API key routing across multiple upstream LLM providers."),
        ],
    },
    {
        "code": "STACK-03",
        "sequence_number": 3,
        "name": "Communication",
        "description": "Messaging, email, push notification, and real-time webhook channels.",
        "base_price": 30,
        "products": [
            ("Telegram Bot API", "Instant bot messaging, inline keyboards, and group alerts via Telegram."),
            ("Discord API", "Rich webhooks, slash commands, and real-time server channels."),
            ("Resend API", "Developer-first transactional email API with React Email templates."),
            ("SendGrid", "High-volume transactional and marketing email delivery platform."),
            ("Firebase Cloud Messaging", "Cross-platform mobile and web push notification service."),
            ("OneSignal", "Unified push, email, and in-app messaging orchestration."),
            ("Custom Webhook Notification", "Flexible HTTP callback engine for custom integrations."),
        ],
    },
    {
        "code": "STACK-04",
        "sequence_number": 4,
        "name": "Knowledge Retrieval",
        "description": "Search APIs, semantic retrieval, and RAG grounding layers.",
        "base_price": 30,
        "products": [
            ("Tavily API", "AI-native real-time web search engineered specifically for RAG pipelines."),
            ("Brave Search API", "Independent web search index with fast JSON API responses."),
            ("Google Programmable Search", "Customizable Google-powered site and web search engine."),
            ("Serper", "Low-latency Google SERP API built for agents and research workflows."),
            ("Algolia", "Instant typo-tolerant full-text and faceted search platform."),
            ("Wikipedia API", "Structured encyclopedic knowledge retrieval for factual grounding."),
            ("OpenAlex", "Open catalog of global scholarly papers, authors, and citations."),
            ("Custom RAG", "Self-hosted embeddings, chunking, and vector retrieval pipeline."),
        ],
    },
    {
        "code": "STACK-05",
        "sequence_number": 5,
        "name": "Database",
        "description": "Persistent data stores, realtime backends, and lightweight storage layers.",
        "base_price": 30,
        "products": [
            ("Supabase", "Open-source Postgres platform with Realtime, Auth, and Storage."),
            ("Firebase", "NoSQL Firestore/RTDB with effortless real-time client sync."),
            ("MongoDB Atlas", "Managed document database built for flexible JSON schemas."),
            ("PostgreSQL Local", "Self-hosted relational powerhouse with ACID transactions."),
            ("MySQL Local", "Reliable open-source SQL database for structured workloads."),
            ("JSON-Based", "Zero-setup file-backed JSON document store for rapid prototypes."),
            ("In-Memory Storage", "Ultra-fast volatile state store for live session/cache workloads."),
        ],
    },
    {
        "code": "STACK-06",
        "sequence_number": 6,
        "name": "Frontend",
        "description": "Web, mobile, and data-app UI frameworks for shipping crisp experiences.",
        "base_price": 30,
        "products": [
            ("React", "Component-driven UI library with the largest ecosystem on the web."),
            ("Next.js", "Full-stack React framework with App Router, SSR, and edge readiness."),
            ("Vue", "Approachable progressive framework with clean reactive templates."),
            ("Angular", "Structured enterprise TypeScript framework with built-in tooling."),
            ("HTML + CSS + JavaScript (Bootstrap)", "Classic lightweight web stack with responsive Bootstrap grid."),
            ("React Native", "Native iOS and Android apps built with shared React logic."),
            ("Flutter", "Cross-platform compiled UI toolkit powered by Dart."),
            ("Streamlit", "Rapid Python-based interactive dashboards and AI demo apps."),
        ],
    },
    {
        "code": "STACK-07",
        "sequence_number": 7,
        "name": "Backend",
        "description": "Server runtimes, REST/WebSocket APIs, and business-logic engines.",
        "base_price": 30,
        "products": [
            ("Node.js + Express", "Minimalist JavaScript API server with massive middleware support."),
            ("FastAPI", "High-performance async Python API framework with auto OpenAPI docs."),
            ("Flask", "Lightweight Python micro-framework ideal for custom architectures."),
            ("Django", "Batteries-included Python web framework with ORM and admin panel."),
            ("NestJS", "Modular, typed Node.js framework inspired by enterprise patterns."),
            ("Spring Boot", "Production-grade Java framework for scalable microservices."),
            ("Custom Node.js or Python Package", "Tailored lightweight runtime or CLI/SDK backend service."),
        ],
    },
    {
        "code": "STACK-08",
        "sequence_number": 8,
        "name": "Authentication / API Gateway",
        "description": "Identity management, access control, tokens, and API gateway layers.",
        "base_price": 30,
        "products": [
            ("Supabase Auth", "Integrated JWT auth with social logins and Row Level Security."),
            ("Firebase Auth", "Drop-in federated identity, email/password, and phone OTP auth."),
            ("Clerk", "Modern drop-in authentication components and organization RBAC."),
            ("Auth0", "Enterprise identity platform with SSO, MFA, and policy rules."),
            ("JWT + Express", "Custom stateless bearer-token auth middleware in Express."),
            ("JWT + FastAPI", "Fast, typed OAuth2/JWT security dependencies in FastAPI."),
            ("Session Authentication", "Stateful server-side cookie sessions with CSRF protection."),
            ("Custom Auth", "Bespoke authentication flow and API gateway authorization layer."),
        ],
    },
]

DEFAULT_GROUPS: List[Tuple[str, str]] = [
    ("A", "Group A"),
    ("B", "Group B"),
    ("C", "Group C"),
    ("D", "Group D"),
]


def seed_core_data(db: Session, is_demo: bool = False) -> None:
    """Idempotently seed event settings, super admin, 4 groups, 8 categories, and all catalog products."""
    settings = get_settings()

    ev = db.query(EventSettings).filter(EventSettings.id == 1).first()
    if not ev:
        ev = EventSettings(
            id=1,
            event_name="STACK MARKET — DEMO SANDBOX" if is_demo else "STACK MARKET",
            tagline="Bid Smart. Build Better. Think Beyond.",
            starting_budget=settings.DEFAULT_STARTING_BUDGET,
            min_bid_increment=settings.DEFAULT_BID_INCREMENT,
            auction_duration_seconds=30 if is_demo else settings.DEFAULT_AUCTION_DURATION_SECONDS,
            extension_seconds=settings.DEFAULT_EXTENSION_SECONDS,
            anti_snipe_enabled=settings.DEFAULT_ANTI_SNIPE_ENABLED,
            anti_snipe_window_seconds=settings.DEFAULT_ANTI_SNIPE_WINDOW_SECONDS,
            anti_snipe_extend_seconds=settings.DEFAULT_ANTI_SNIPE_EXTEND_SECONDS,
        )
        db.add(ev)
        db.flush()

    admin = db.query(Admin).filter(Admin.username == settings.ADMIN_USERNAME).first()
    if not admin:
        admin = Admin(
            username=settings.ADMIN_USERNAME,
            email=settings.ADMIN_EMAIL,
            full_name="Super Admin",
            role="super_admin",
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            is_active=True,
        )
        db.add(admin)
        db.flush()

    # Categories & Products
    for cat_data in CATEGORY_CATALOG:
        cat = db.query(Category).filter(Category.code == cat_data["code"]).first()
        if not cat:
            cat = Category(
                code=cat_data["code"],
                name=cat_data["name"],
                description=cat_data["description"],
                sequence_number=cat_data["sequence_number"],
                base_price=cat_data["base_price"],
            )
            db.add(cat)
            db.flush()
        for prod_name, prod_desc in cat_data["products"]:
            existing_prod = (
                db.query(Product)
                .filter(Product.category_id == cat.id, Product.product_name == prod_name)
                .first()
            )
            if not existing_prod:
                db.add(
                    Product(
                        category_id=cat.id,
                        product_name=prod_name,
                        description=prod_desc,
                        base_price=cat_data["base_price"],
                        available_slots=2,  # 7-8 products * 2 = 14-16 slots >= 10 teams per group
                        is_active=True,
                    )
                )

    db.flush()

    first_cat = db.query(Category).order_by(Category.sequence_number.asc()).first()

    # Groups A, B, C, D
    for g_code, g_name in DEFAULT_GROUPS:
        grp = db.query(Group).filter(Group.group_code == g_code).first()
        if not grp:
            grp = Group(
                group_code=g_code,
                group_name=g_name,
                status="idle",
                current_category_id=first_cat.id if first_cat else None,
                completed_categories_count=0,
            )
            db.add(grp)
    db.flush()

    # Dedicated group-locked moderators (mod_a..mod_d): only seeded if password is supplied via env
    for g_code, g_name in DEFAULT_GROUPS:
        grp = db.query(Group).filter(Group.group_code == g_code).first()
        mod_username = f"mod_{g_code.lower()}"
        mod = db.query(Admin).filter(Admin.username == mod_username).first()
        configured_pw = getattr(settings, f"MODERATOR_PASSWORD_{g_code}", None)
        if not mod and grp and configured_pw and configured_pw.strip():
            mod = Admin(
                username=mod_username,
                email=f"{mod_username}@stackmarket.local",
                full_name=f"{g_name} Moderator",
                role="moderator",
                assigned_group_id=grp.id,
                password_hash=hash_password(configured_pw.strip()),
                is_active=True,
            )
            db.add(mod)

    db.commit()


def generate_bulk_teams(
    db: Session,
    count_per_group: int = 10,
    starting_budget: int = 500,
    prefix: str = "SM",
    password_prefix: str = "Stack",
) -> List[Dict]:
    """Create sample/event teams across all 4 groups with unique credentials."""
    groups = db.query(Group).order_by(Group.group_code.asc()).all()
    created_credentials: List[Dict] = []

    team_names = [
        "ByteForge", "NeuralPulse", "CloudShift", "VectorOps", "SyntaxLab",
        "DataGrid", "PixelCraft", "ZeroLatency", "PromptForge", "QuantumNode",
        "AlphaStack", "BuildMatrix", "CodeVortex", "DeltaCore", "EdgeRunner",
        "FlowEngine", "GitPilot", "HyperScale", "InfraLoop", "JetStream",
        "KernelOps", "LogicWave", "MeshLab", "NexusAI", "OrbitDev",
        "PacketFlow", "QueryCraft", "RuntimeX", "SignalHub", "TurboStack",
        "UnitTest", "VaultSync", "WireFrame", "XenonLabs", "YieldCore",
        "ZephyrAI", "ApexBuild", "BinaryArc", "CyberNode", "DeepStack",
    ]
    idx = 0
    for grp in groups:
        existing_in_group = db.query(Team).filter(Team.group_id == grp.id).count()
        needed = max(0, count_per_group - existing_in_group)
        for n in range(1, needed + 1):
            seq = existing_in_group + n
            team_code = f"{prefix}-{grp.group_code}{seq:02d}"
            while db.query(Team).filter(Team.team_code == team_code).first():
                seq += 1
                team_code = f"{prefix}-{grp.group_code}{seq:02d}"
            raw_name = team_names[idx % len(team_names)]
            team_name = f"{raw_name}" if idx < len(team_names) else f"{raw_name} {seq}"
            idx += 1
            plain_pw = f"{password_prefix}@{grp.group_code}{seq:02d}"
            team = Team(
                team_code=team_code,
                team_name=team_name,
                group_id=grp.id,
                password_hash=hash_password(plain_pw),
                wallet_balance=starting_budget,
                starting_budget=starting_budget,
                is_active=True,
            )
            db.add(team)
            db.flush()
            db.add(
                Transaction(
                    team_id=team.id,
                    transaction_type="initial_credit",
                    amount=starting_budget,
                    balance_after=starting_budget,
                    reference_id=f"INIT-{team_code}",
                    description=f"Initial Stack Coins allocation ({starting_budget} SC)",
                )
            )
            created_credentials.append(
                {
                    "team_code": team_code,
                    "team_name": team_name,
                    "group_code": grp.group_code,
                    "group_name": grp.group_name,
                    "password": plain_pw,
                    "starting_budget": starting_budget,
                }
            )

    db.commit()
    return created_credentials


def write_audit_log(
    db: Session,
    admin: Admin | None,
    action: str,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        admin_id=admin.id if admin else None,
        admin_username=admin.username if admin else "system",
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        details=details or {},
    )
    db.add(entry)
    return entry
