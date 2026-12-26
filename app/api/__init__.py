from app.api.messages import router as messages_router
from app.api.deadlines import router as deadlines_router
from app.api.reminders import router as reminders_router
from app.api.notifications import router as notifications_router
from app.api.students import router as students_router
from app.api.sources import router as sources_router
from app.api.preferences import router as preferences_router
from app.api.administrators import router as administrators_router

all_routers = (
    messages_router, deadlines_router, reminders_router, notifications_router,
    students_router, sources_router, preferences_router, administrators_router,
)
