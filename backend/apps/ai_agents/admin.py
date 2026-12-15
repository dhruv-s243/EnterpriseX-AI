from django.contrib import admin

from .models import (
    AgentExecutionRun,
    AgentRegistry,
    Conversation,
    ConversationMessage,
)

admin.site.register(AgentRegistry)
admin.site.register(Conversation)
admin.site.register(ConversationMessage)
admin.site.register(AgentExecutionRun)
