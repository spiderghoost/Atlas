from django.contrib import admin
from apps.platform_core.models import (
    UserProfile, AuthToken, FamilyWalletMember, WalletExpenseLog,
    CommunityPriceReport, TeachingChallenge, StudentSimulationSubmission,
    TrackRecordEntry, UserFeedback, NewsSourceConfig, AdminAgentProposal,
    AgentCycleRun, BugReport,
)

admin.site.register(UserProfile)
admin.site.register(AuthToken)
admin.site.register(FamilyWalletMember)
admin.site.register(WalletExpenseLog)
admin.site.register(CommunityPriceReport)
admin.site.register(TeachingChallenge)
admin.site.register(StudentSimulationSubmission)
admin.site.register(TrackRecordEntry)
admin.site.register(UserFeedback)
admin.site.register(NewsSourceConfig)
admin.site.register(AgentCycleRun)
admin.site.register(AdminAgentProposal)
admin.site.register(BugReport)
