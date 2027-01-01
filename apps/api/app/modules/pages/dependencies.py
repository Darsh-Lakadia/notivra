from typing import Annotated

from fastapi import Depends, Request

from app.core.db import SessionDep
from app.core.rate_limit import LimiterDep
from app.modules.audit.dependencies import AuditDep
from app.modules.pages.comments import PageComments
from app.modules.pages.databases import PageDatabases
from app.modules.pages.files import PageFiles
from app.modules.pages.inbox import PageInbox
from app.modules.pages.revisions import PageRevisions
from app.modules.pages.service import PageService
from app.modules.pages.sharing import PageSharing
from app.modules.pages.transfer import PageTransfer


def get_page_service(request: Request, session: SessionDep, audit: AuditDep) -> PageService:
    return PageService(session, audit=audit, realtime=request.app.state.realtime)


PageServiceDep = Annotated[PageService, Depends(get_page_service)]


def get_page_files(request: Request, session: SessionDep, limiter: LimiterDep) -> PageFiles:
    state = request.app.state
    return PageFiles(
        session,
        storage=state.storage,
        limiter=limiter,
        jobs=state.jobs,
        max_bytes=state.settings.max_upload_bytes,
    )


PageFilesDep = Annotated[PageFiles, Depends(get_page_files)]


def get_page_revisions(request: Request, session: SessionDep) -> PageRevisions:
    return PageRevisions(session, realtime=request.app.state.realtime)


PageRevisionsDep = Annotated[PageRevisions, Depends(get_page_revisions)]


def get_page_databases(request: Request, session: SessionDep, audit: AuditDep) -> PageDatabases:
    state = request.app.state
    return PageDatabases(session, audit=audit, realtime=state.realtime, jobs=state.jobs)


PageDatabasesDep = Annotated[PageDatabases, Depends(get_page_databases)]


def get_page_sharing(
    request: Request, session: SessionDep, audit: AuditDep, limiter: LimiterDep
) -> PageSharing:
    state = request.app.state
    return PageSharing(
        session, storage=state.storage, audit=audit, realtime=state.realtime, limiter=limiter
    )


PageSharingDep = Annotated[PageSharing, Depends(get_page_sharing)]


def get_page_comments(request: Request, session: SessionDep) -> PageComments:
    return PageComments(session, realtime=request.app.state.realtime)


PageCommentsDep = Annotated[PageComments, Depends(get_page_comments)]


def get_page_inbox(request: Request, session: SessionDep) -> PageInbox:
    return PageInbox(session, realtime=request.app.state.realtime)


PageInboxDep = Annotated[PageInbox, Depends(get_page_inbox)]


def get_page_transfer(request: Request, session: SessionDep) -> PageTransfer:
    state = request.app.state
    return PageTransfer(session, jobs=state.jobs, storage=state.storage)


PageTransferDep = Annotated[PageTransfer, Depends(get_page_transfer)]
