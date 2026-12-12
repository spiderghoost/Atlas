import secrets
from datetime import timedelta
from django.db import models
from django.utils import timezone
from django.contrib.auth import get_user_model
from apps.warehouse.models import Country
from apps.realtime.models import UserHousehold, NewsHeadline

User = get_user_model()


class UserProfile(models.Model):
    """Extended user profile implementing RBAC, Arabic-First preferences, and Privacy-by-Design (NFR-03)."""
    ROLE_CHOICES = [
        ("citizen", "Citizen"),
        ("analyst", "Analyst / Policymaker"),
        ("teacher", "Teacher / Professor"),
        ("student", "Student"),
        ("org_admin", "Organization Admin"),
        ("admin", "Platform Admin"),
    ]
    LANG_CHOICES = [
        ("ar", "Arabic"),
        ("en", "English"),
    ]
    INCOME_BRACKETS = [
        ("0-5000", "Under 5,000"),
        ("5000-10000", "5,000 - 10,000"),
        ("10000-15000", "10,000 - 15,000"),
        ("15000-25000", "15,000 - 25,000"),
        ("25000-45000", "25,000 - 45,000"),
        ("45000+", "45,000+"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="atlas_profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="citizen", db_index=True)
    preferred_lang = models.CharField(max_length=5, choices=LANG_CHOICES, default="ar")
    large_text_mode = models.BooleanField(default=False, help_text="NFR-08 accessibility large text")
    country_iso3 = models.CharField(max_length=3, default="EGY", db_index=True)
    city = models.CharField(max_length=100, default="Cairo")
    currency = models.CharField(max_length=10, default="EGP")
    income_bracket = models.CharField(max_length=30, default="10000-15000")
    monthly_rent = models.FloatField(default=3500.0)
    additional_expenses = models.JSONField(
        default=list,
        blank=True,
        help_text="Recurring monthly obligations beyond rent, e.g. [{'name': 'School Fees', 'amount': 1500}]",
    )
    family_size = models.PositiveIntegerField(default=4)
    dietary_constraints = models.JSONField(default=list, blank=True)
    savings_amount = models.FloatField(default=50000.0)
    telegram_chat_id = models.CharField(max_length=64, blank=True, db_index=True)
    telegram_username = models.CharField(max_length=64, blank=True, default="")
    telegram_link_code = models.CharField(max_length=32, blank=True, default="", db_index=True)
    daily_brief_time = models.CharField(max_length=10, default="08:00")
    daily_brief_enabled = models.BooleanField(default=True)
    is_guest = models.BooleanField(default=False, db_index=True)
    email_verified = models.BooleanField(default=False, db_index=True)
    auth_provider = models.CharField(max_length=24, default="password")
    provisioned_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="provisioned_profiles",
    )
    classroom_code = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def total_additional_expenses(self) -> float:
        total = 0.0
        for item in (self.additional_expenses or []):
            if isinstance(item, dict):
                try:
                    total += max(0.0, float(item.get("amount", 0) or 0))
                except (TypeError, ValueError):
                    pass
        return round(total, 2)

    def total_fixed_obligations(self) -> float:
        return round(max(0.0, float(self.monthly_rent or 0.0)) + self.total_additional_expenses(), 2)

    def ensure_telegram_link_code(self) -> str:
        if not self.telegram_link_code:
            self.telegram_link_code = f"ATLAS-{secrets.token_hex(3).upper()}"
            self.save(update_fields=["telegram_link_code"])
        return self.telegram_link_code

    def income_midpoint(self) -> float:
        mapping = {
            "0-5000": 4000.0,
            "5000-10000": 7500.0,
            "10000-15000": 12500.0,
            "15000-25000": 20000.0,
            "25000-45000": 35000.0,
            "45000+": 60000.0,
        }
        if self.income_bracket in mapping:
            return mapping[self.income_bracket]
        try:
            parts = [float(p.replace(",", "").replace("+", "").strip()) for p in self.income_bracket.split("-") if p.strip()]
            return sum(parts) / len(parts) if parts else 12500.0
        except Exception:
            return 12500.0

    def income_range_bounds(self):
        mapping = {
            "0-5000": (3000.0, 5000.0),
            "5000-10000": (5000.0, 10000.0),
            "10000-15000": (10000.0, 15000.0),
            "15000-25000": (15000.0, 25000.0),
            "25000-45000": (25000.0, 45000.0),
            "45000+": (45000.0, 75000.0),
        }
        return mapping.get(self.income_bracket, (10000.0, 15000.0))

    def __str__(self):
        return f"{self.user.username} [{self.role}] ({self.country_iso3}/{self.city})"


class AuthToken(models.Model):
    """Signed Bearer token for API clients, Telegram sync, and SPAs alongside Django session cookies."""
    IDLE_TIMEOUT_SECONDS = 3600  # 60 minutes inactivity auto-logout
    GUEST_SESSION_SECONDS = 60   # Strict 60-second guest preview

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="atlas_tokens")
    key = models.CharField(max_length=80, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_activity_at = models.DateTimeField(default=timezone.now, db_index=True)
    is_guest_token = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True)

    @classmethod
    def issue_for(
        cls,
        user: User,
        days: int = 14,
        seconds: int | None = None,
        is_guest: bool = False,
    ) -> "AuthToken":
        now = timezone.now()
        exp = now + timedelta(seconds=int(seconds)) if seconds is not None else now + timedelta(days=days)
        token_key = f"atlas_{secrets.token_urlsafe(36)}"
        return cls.objects.create(
            user=user,
            key=token_key,
            expires_at=exp,
            last_activity_at=now,
            is_guest_token=bool(is_guest),
            is_active=True,
        )

    def get_expiry_reason(self, now=None) -> str:
        cur = now or timezone.now()
        if not self.is_active:
            return "revoked"
        if self.expires_at <= cur:
            return "guest_expired" if self.is_guest_token else "expired"
        idle_limit = int(self.IDLE_TIMEOUT_SECONDS)
        if self.last_activity_at and (cur - self.last_activity_at).total_seconds() >= idle_limit:
            return "idle_timeout"
        return ""

    def is_valid(self, now=None) -> bool:
        return self.get_expiry_reason(now=now) == ""

    def touch(self, now=None) -> None:
        """Throttled activity heartbeat (writes at most once every 30s to avoid DB write contention)."""
        cur = now or timezone.now()
        if not self.last_activity_at or (cur - self.last_activity_at).total_seconds() >= 30:
            self.last_activity_at = cur
            AuthToken.objects.filter(pk=self.pk).update(last_activity_at=cur)


class FamilyWalletMember(models.Model):
    """FR-07 Family Mode: up to 5 family members share one household wallet and log expenses."""
    household = models.ForeignKey(UserHousehold, on_delete=models.CASCADE, related_name="family_members")
    member_name = models.CharField(max_length=80)
    relation = models.CharField(max_length=40, default="Member")
    telegram_handle = models.CharField(max_length=64, blank=True)
    can_edit_budget = models.BooleanField(default=False)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added_at"]

    def __str__(self):
        return f"{self.member_name} ({self.relation}) -> Household #{self.household_id}"


class WalletExpenseLog(models.Model):
    """FR-07 & FR-11: Logged household expenses from Telegram Wallet Bot, web UI, or voice note."""
    CATEGORY_CHOICES = [
        ("Kitchen", "Kitchen & Food"),
        ("Transport", "Transport & Fuel"),
        ("Utilities", "Utilities & Bills"),
    ]
    CHANNEL_CHOICES = [
        ("web", "Web App"),
        ("telegram", "Telegram Bot"),
        ("voice", "Voice Note"),
    ]

    household = models.ForeignKey(UserHousehold, on_delete=models.CASCADE, related_name="expense_logs")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="expense_logs")
    member_name = models.CharField(max_length=80, default="Owner")
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, db_index=True)
    amount = models.FloatField()
    currency = models.CharField(max_length=10, default="EGP")
    items = models.JSONField(default=list, blank=True)
    raw_text = models.TextField(blank=True)
    source_channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, default="web")
    logged_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-logged_at"]

    def __str__(self):
        return f"{self.category}: {self.amount} {self.currency} ({self.source_channel})"


class CommunityPriceReport(models.Model):
    """FR-12 & FR-13: Crowdsourced real local prices for 20 staple items with automatic outlier flagging."""
    MODERATION_CHOICES = [
        ("approved", "Approved"),
        ("flagged", "Flagged Outlier"),
        ("removed", "Removed by Admin"),
    ]

    country_iso3 = models.CharField(max_length=3, default="EGY", db_index=True)
    city = models.CharField(max_length=80, default="Cairo", db_index=True)
    area = models.CharField(max_length=100, default="Nasr City", db_index=True)
    item_code = models.CharField(max_length=50, db_index=True)
    item_name_en = models.CharField(max_length=120)
    item_name_ar = models.CharField(max_length=120)
    unit = models.CharField(max_length=40, default="1 kg")
    reported_price = models.FloatField()
    currency = models.CharField(max_length=10, default="EGP")
    reported_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="price_reports")
    is_flagged_outlier = models.BooleanField(default=False, db_index=True)
    outlier_reason = models.CharField(max_length=255, blank=True)
    moderation_status = models.CharField(max_length=20, choices=MODERATION_CHOICES, default="approved", db_index=True)
    reported_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-reported_at"]
        indexes = [
            models.Index(fields=["country_iso3", "item_code", "moderation_status"]),
        ]

    def __str__(self):
        return f"{self.item_code} @ {self.reported_price} {self.currency} ({self.area}, {self.moderation_status})"


class Organization(models.Model):
    """Normalized 3NF tenant table: Universities, Institutes, or Enterprises created by Platform Admin."""
    ORG_TYPES = [
        ("university", "University / College"),
        ("school", "School"),
        ("research", "Research Institute / Think Tank"),
        ("government", "Public Institution / Ministry"),
        ("enterprise", "Organization / Enterprise"),
    ]

    name = models.CharField(max_length=160, unique=True)
    slug = models.SlugField(max_length=80, unique=True, db_index=True)
    org_type = models.CharField(max_length=24, choices=ORG_TYPES, default="university")
    country_iso3 = models.CharField(max_length=3, default="EGY", db_index=True)
    contact_email = models.EmailField(blank=True, default="")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_organizations")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.org_type})"


class OrganizationMembership(models.Model):
    """Normalized M:N membership joining a User to an Organization with explicit role and audit trail."""
    ORG_ROLE_CHOICES = [
        ("org_admin", "Organization Admin"),
        ("teacher", "Teacher / Professor"),
        ("analyst", "Analyst"),
        ("student", "Student"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="org_memberships")
    org_role = models.CharField(max_length=20, choices=ORG_ROLE_CHOICES, db_index=True)
    added_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="provisioned_memberships")
    is_active = models.BooleanField(default=True, db_index=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["organization__name", "org_role", "user__username"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_org_user_membership"),
        ]
        indexes = [
            models.Index(fields=["organization", "org_role", "is_active"]),
        ]

    def __str__(self):
        return f"{self.user.username} @ {self.organization.name} [{self.org_role}]"


class Classroom(models.Model):
    """Normalized classroom owned by an Organization and led by a Teacher."""
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="classrooms")
    teacher = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="taught_classrooms")
    code = models.CharField(max_length=32, unique=True, db_index=True)
    title = models.CharField(max_length=160)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_classrooms")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["organization__name", "code"]

    def __str__(self):
        return f"[{self.code}] {self.title} ({self.organization.name})"


class ClassroomEnrollment(models.Model):
    """Normalized M:N enrollment assigning provisioned Students into Classrooms."""
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="enrollments")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="classroom_enrollments")
    enrolled_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="enrolled_students_audit")
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-enrolled_at"]
        constraints = [
            models.UniqueConstraint(fields=["classroom", "student"], name="unique_classroom_student_enrollment"),
        ]

    def __str__(self):
        return f"{self.student.username} -> {self.classroom.code}"


class SocialAuthIdentity(models.Model):
    """Normalized external OAuth identity (e.g., Google Sign-In) linked 1:N to a Django User."""
    PROVIDER_CHOICES = [
        ("google", "Google"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="social_identities")
    provider = models.CharField(max_length=24, choices=PROVIDER_CHOICES, default="google", db_index=True)
    provider_uid = models.CharField(max_length=128, db_index=True)
    email = models.EmailField(db_index=True)
    picture_url = models.URLField(max_length=500, blank=True, default="")
    linked_at = models.DateTimeField(auto_now_add=True)
    last_login_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "provider_uid"], name="unique_social_provider_uid"),
        ]

    def __str__(self):
        return f"{self.provider}:{self.email} -> {self.user.username}"


class EmailVerificationCode(models.Model):
    """Cryptographically hashed 6-digit email verification / OTP code with expiry and attempt cap."""
    PURPOSE_CHOICES = [
        ("signup", "Email Confirmation"),
        ("login", "Email Code Sign-In"),
        ("invite", "Provisioned Account Activation"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="email_codes")
    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=64)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES, default="signup", db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    expires_at = models.DateTimeField(db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["email", "purpose", "-created_at"]),
        ]

    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at


class TeachingChallenge(models.Model):
    """FR-24 Teaching & Simulation Lab: Teacher-authored crisis challenges scoped to Organization & Classroom."""
    title = models.CharField(max_length=200)
    title_ar = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    description_ar = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_challenges")
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="challenges")
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name="challenges")
    classroom_code = models.CharField(max_length=32, default="ECON-401", db_index=True)
    country_iso3 = models.CharField(max_length=3, default="EGY")
    is_synthetic = models.BooleanField(default=False)
    crisis_reference_id = models.CharField(max_length=100, blank=True)
    initial_state = models.JSONField(default=dict)
    goal_description = models.TextField(default="Keep food affordable without exhausting reserves or causing shortages.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.classroom_code}] {self.title}"


class StudentSimulationSubmission(models.Model):
    """FR-24: Tracks each student's step-by-step policy lever moves, deterministic score, and feedback."""
    challenge = models.ForeignKey(TeachingChallenge, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="simulation_submissions")
    steps_log = models.JSONField(default=list)
    current_state = models.JSONField(default=dict)
    score = models.IntegerField(default=50)
    shortage_risk_pct = models.FloatField(default=25.0)
    budget_health_pct = models.FloatField(default=60.0)
    food_affordability_pct = models.FloatField(default=55.0)
    completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["challenge", "student"], name="unique_student_challenge_submission")
        ]

    def __str__(self):
        return f"{self.student.username} -> {self.challenge.title}: score={self.score}"


class TrackRecordEntry(models.Model):
    """FR-25 ATLAS Track Record: Public transparent log comparing ATLAS predictions vs actual outcomes."""
    STATUS_CHOICES = [
        ("accurate", "Within Predicted Range"),
        ("missed", "Missed / Outside Range"),
        ("pending", "Pending Verification"),
    ]
    country_iso3 = models.CharField(max_length=3, default="EGY", db_index=True)
    category = models.CharField(max_length=60)
    prediction_date = models.DateField()
    verification_date = models.DateField(null=True, blank=True)
    predicted_summary_en = models.CharField(max_length=300)
    predicted_summary_ar = models.CharField(max_length=300)
    predicted_low = models.FloatField()
    predicted_high = models.FloatField()
    actual_value = models.FloatField(null=True, blank=True)
    unit = models.CharField(max_length=30, default="%")
    outcome_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="accurate")
    lesson_learned_en = models.TextField(blank=True)
    lesson_learned_ar = models.TextField(blank=True)

    class Meta:
        ordering = ["-prediction_date"]


class UserFeedback(models.Model):
    """FR-25 'Was This Useful?' thumbs up/down on cards, recommendations, and chat answers."""
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    target_type = models.CharField(max_length=40, db_index=True)  # headline, buy_or_wait, ask_atlas, basket
    target_id = models.CharField(max_length=100, db_index=True)
    is_useful = models.BooleanField()
    comment = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class NewsSourceConfig(models.Model):
    """FR-26 Admin Control Panel: Configurable RSS feeds & trust tiers for Anti-Panic Guard."""
    TRUST_CHOICES = [
        ("confirmed", "Tier 1 — Confirmed Wire / Institutional"),
        ("standard", "Tier 2 — Standard News Outlet"),
        ("unverified", "Tier 3 — Unverified / Single-Source"),
    ]
    name = models.CharField(max_length=120, unique=True)
    rss_url = models.URLField(max_length=500)
    trust_tier = models.CharField(max_length=20, choices=TRUST_CHOICES, default="confirmed")
    region_focus = models.CharField(max_length=80, default="Global / MENA")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.trust_tier})"


class CitizenGroundReport(models.Model):
    """
    Voices From Inside — Direct resident ground-truth stories & lived economic stress ratings (1-5).
    Captures everyday household reality inside each country alongside official WDI/IMF statistics.
    """
    PAIN_CATEGORIES = [
        ("food_prices", "Food & Grocery Prices"),
        ("rent_housing", "Rent & Housing"),
        ("electricity_fuel", "Electricity, Water & Fuel"),
        ("currency_fx", "Currency & Savings Erosion"),
        ("jobs_salaries", "Jobs & Salary Stagnation"),
        ("healthcare_services", "Healthcare & Education"),
    ]
    SOURCE_TYPES = [
        ("resident_live", "Live Resident Report"),
        ("survey_benchmark", "Regional Household Survey / Ground Dispatch"),
    ]
    STATUS_CHOICES = [
        ("approved", "Approved"),
        ("flagged", "Flagged for Review"),
    ]

    country_iso3 = models.CharField(max_length=3, db_index=True)
    city = models.CharField(max_length=100, blank=True, default="")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="ground_reports")
    reporter_name = models.CharField(max_length=80, default="Local Resident")
    pain_category = models.CharField(max_length=32, choices=PAIN_CATEGORIES, default="food_prices", db_index=True)
    stress_level = models.PositiveSmallIntegerField(default=3, help_text="1 (Calm) to 5 (Severe daily strain)")
    story = models.TextField(help_text="Short lived-experience report in Arabic or English")
    story_ar = models.TextField(blank=True, default="", help_text="Optional Arabic translation for survey benchmarks")
    source_type = models.CharField(max_length=24, choices=SOURCE_TYPES, default="resident_live", db_index=True)
    source_label = models.CharField(max_length=120, blank=True, default="ATLAS Resident Pulse")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="approved", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.country_iso3} [{self.pain_category}] {self.stress_level}/5 — {self.reporter_name}"


class AgentCycleRun(models.Model):
    """
    24/7 Autonomous Multi-Agent Site Coordinator execution record.
    Stores the full 3-tier execution trace (Director -> Sub-Agents -> Sub-Sub-Agents),
    runtime metrics, safe auto-fixes taken, and bilingual executive summary.
    """
    MODE_CHOICES = [
        ("light", "Hourly Lightweight Watchdog"),
        ("deep", "6-Hour Deep Internet & Country Sweep"),
        ("manual", "Admin On-Demand Sweep"),
    ]
    STATUS_CHOICES = [
        ("running", "Running"),
        ("completed", "Completed"),
        ("partial", "Completed with Warnings"),
        ("failed", "Failed"),
    ]

    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default="light", db_index=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="running", db_index=True)
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_sec = models.FloatField(default=0.0)
    agents_invoked = models.PositiveSmallIntegerField(default=0)
    subagents_invoked = models.PositiveSmallIntegerField(default=0)
    auto_actions_taken = models.PositiveSmallIntegerField(default=0)
    proposals_created = models.PositiveSmallIntegerField(default=0)
    alerts_sent = models.PositiveSmallIntegerField(default=0)
    summary_en = models.TextField(blank=True, default="")
    summary_ar = models.TextField(blank=True, default="")
    agent_tree = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"AgentRun #{self.id} [{self.mode}/{self.status}] proposals={self.proposals_created} auto={self.auto_actions_taken}"


class AdminAgentProposal(models.Model):
    """
    Actionable recommendation or 24/7 auto-fix logged by the ATLAS Site Coordinator Agent.
    Deduplicated via dedup_key so recurring 24/7 sweeps never flood the Admin inbox.
    """
    CATEGORY_CHOICES = [
        ("country_alert", "Country & Risk Watch"),
        ("data_freshness", "Data & Market Freshness"),
        ("news_source", "News Sources & Feeds"),
        ("content_quality", "Content & User Pulse"),
        ("web_intel", "Internet & Official Releases"),
        ("feature_idea", "Site Expansion & Features"),
    ]
    SEVERITY_CHOICES = [
        ("critical", "Critical"),
        ("high", "High"),
        ("medium", "Medium"),
        ("low", "Low"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending Admin Review"),
        ("auto_applied", "Auto-Applied (Safe 24/7)"),
        ("approved", "Approved & Executed"),
        ("dismissed", "Dismissed"),
        ("reverted", "Reverted by Admin"),
    ]

    run = models.ForeignKey(AgentCycleRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="proposals")
    dedup_key = models.CharField(max_length=140, db_index=True)
    agent_name = models.CharField(max_length=64, default="ATLAS-Director")
    sub_agent_name = models.CharField(max_length=64, blank=True, default="")
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default="web_intel", db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default="medium", db_index=True)
    title_en = models.CharField(max_length=240)
    title_ar = models.CharField(max_length=240, blank=True, default="")
    rationale_en = models.TextField()
    rationale_ar = models.TextField(blank=True, default="")
    suggested_action_en = models.TextField()
    suggested_action_ar = models.TextField(blank=True, default="")
    action_type = models.CharField(max_length=48, default="advisory_feature")
    action_payload = models.JSONField(default=dict, blank=True)
    evidence_urls = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    auto_executed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_agent_proposals")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    execution_result = models.TextField(blank=True, default="")
    rollback_snapshot = models.JSONField(default=dict, blank=True)
    reverted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reverted_agent_proposals")
    reverted_at = models.DateTimeField(null=True, blank=True)
    revert_result = models.TextField(blank=True, default="")
    telegram_notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "severity", "-created_at"]),
            models.Index(fields=["dedup_key", "status"]),
        ]

    def __str__(self):
        return f"[{self.severity.upper()}/{self.status}] {self.title_en[:70]}"


class UserActivityEvent(models.Model):
    """
    Privacy-safe product analytics & behavioral data science event log.
    Records page views, active foreground dwell time, role segmentation (student/teacher/analyst/citizen/etc.),
    country explorations, AI feature clicks, and reel engagement for the Admin Data Science Studio.
    """
    EVENT_CHOICES = [
        ("page_view", "Page View"),
        ("page_dwell", "Active Time on Page"),
        ("country_view", "Country Explored"),
        ("ai_chart_explain", "AI Chart Explanation"),
        ("reel_vote", "News Reel Like/Dislike"),
        ("reel_explain", "News Reel AI Explanation"),
        ("whatif_sim", "What-If Simulation"),
        ("shock_sim", "Global Shock Simulation"),
        ("ask_ai", "Ask ATLAS AI"),
        ("market_plan", "Smart Basket Action"),
        ("lab_submit", "Teaching Lab Submission"),
    ]
    ROLE_CHOICES = [
        ("citizen", "Citizen"),
        ("student", "Student"),
        ("teacher", "Teacher"),
        ("analyst", "Analyst"),
        ("org_admin", "Organization Admin"),
        ("admin", "Platform Admin"),
        ("guest", "Guest"),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity_events")
    session_key = models.CharField(max_length=64, db_index=True, default="anon")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="guest", db_index=True)
    event_type = models.CharField(max_length=32, choices=EVENT_CHOICES, default="page_view", db_index=True)
    page_key = models.CharField(max_length=48, db_index=True, default="overview")
    page_path = models.CharField(max_length=200, blank=True, default="")
    duration_sec = models.FloatField(default=0.0)
    target_id = models.CharField(max_length=80, blank=True, default="", db_index=True)
    lang = models.CharField(max_length=8, default="en")
    device_type = models.CharField(max_length=16, default="desktop")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "page_key", "-created_at"]),
            models.Index(fields=["event_type", "page_key", "-created_at"]),
            models.Index(fields=["session_key", "-created_at"]),
        ]

    def __str__(self):
        return f"[{self.role}] {self.event_type} @ {self.page_key} ({self.duration_sec:.1f}s)"


class BugReport(models.Model):
    """
    User-submitted bug report captured from any ATLAS page with automatic page/URL attribution,
    unique sequential Bug ID (BUG-0001...), support email notification, and Admin Solved workflow.
    """
    SEVERITY_CHOICES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("critical", "Critical"),
    ]
    STATUS_CHOICES = [
        ("open", "Open"),
        ("solved", "Solved"),
    ]

    bug_id = models.CharField(max_length=24, unique=True, db_index=True)
    reporter = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="bug_reports")
    reporter_username = models.CharField(max_length=120, blank=True, default="Visitor")
    reporter_email = models.CharField(max_length=160, blank=True, default="")
    reporter_role = models.CharField(max_length=24, blank=True, default="visitor")
    page_path = models.CharField(max_length=240, db_index=True)
    page_name = models.CharField(max_length=120, db_index=True, default="ATLAS Page")
    title = models.CharField(max_length=200)
    description = models.TextField()
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default="medium", db_index=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="open", db_index=True)
    viewport = models.CharField(max_length=40, blank=True, default="")
    user_agent = models.CharField(max_length=240, blank=True, default="")
    email_sent = models.BooleanField(default=False)
    email_recipient = models.CharField(max_length=160, blank=True, default="")
    solved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="solved_bug_reports")
    solved_at = models.DateTimeField(null=True, blank=True)
    admin_note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["page_path", "status"]),
        ]

    @classmethod
    def generate_next_bug_id(cls) -> str:
        last = cls.objects.order_by("-id").values_list("id", flat=True).first() or 0
        seq = last + 1
        while True:
            cand = f"BUG-{seq:04d}"
            if not cls.objects.filter(bug_id=cand).exists():
                return cand
            seq += 1

    def __str__(self):
        return f"{self.bug_id} [{self.status.upper()}] {self.page_name}: {self.title[:60]}"
