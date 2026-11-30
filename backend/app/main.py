from contextlib import asynccontextmanager
import logging
import re
import secrets

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.api.system import router
from app.api.application import router as application_router
from app.domain.errors import BusinessError
from app.config import Settings
from app.database import make_engine, sessions


def create_app(settings=None, engine=None):
    settings = settings or Settings.from_env()
    owned_engine = engine is None
    db_engine = engine if engine is not None else make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_):
        yield
        if owned_engine:
            db_engine.dispose()

    application = FastAPI(title="Refund Review — Transaction Error Management", version="2.0.0", lifespan=lifespan)
    application.state.settings = settings
    application.state.sessions = sessions(db_engine)
    application.include_router(router)
    application.include_router(application_router)

    @application.middleware('http')
    async def private_session(request, call_next):
        origin = request.headers.get('origin')
        if request.method not in {'GET', 'HEAD', 'OPTIONS'} and origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
            return JSONResponse({'code': 'origin_not_allowed'}, status_code=403)
        cookie = request.cookies.get('refund-review_session', '')
        fresh = not re.fullmatch(r'[a-f0-9]{64}', cookie)
        request.state.browser_session = secrets.token_hex(32) if fresh else cookie
        response = await call_next(request)
        if fresh:
            response.set_cookie('refund-review_session', request.state.browser_session, httponly=True, samesite='strict', max_age=86400)
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @application.exception_handler(BusinessError)
    async def business_error(request, error):
        status = 409 if error.code in {'file_already_imported', 'preview_consumed', 'preview_changed', 'batch_changed'} else 404 if error.code in {'preview_not_found', 'record_not_found'} else 400
        return JSONResponse({'code': error.code, 'details': error.details}, status_code=status)

    @application.exception_handler(SQLAlchemyError)
    async def database_error(request, error):
        logging.getLogger(__name__).error('Database operation failed (%s)', type(error).__name__)
        return JSONResponse({'code': 'database_unavailable'}, status_code=503)

    @application.exception_handler(Exception)
    async def unexpected_error(request, error):
        logging.getLogger(__name__).error('Application operation failed (%s)', type(error).__name__)
        return JSONResponse({'code': 'operation_failed'}, status_code=500)

    if (settings.frontend_dir / 'assets').exists():
        application.mount('/assets', StaticFiles(directory=settings.frontend_dir / 'assets'), name='assets')

    @application.get('/guide', include_in_schema=False)
    def guide():
        path = settings.frontend_dir / 'Refund_Review_Guide.html'
        if not path.exists():
            return JSONResponse({'code': 'not_found'}, status_code=404)
        return FileResponse(path, headers={'Cache-Control': 'no-cache'})

    @application.get('/{path:path}', include_in_schema=False)
    def frontend(path: str):
        if path.startswith('api/'):
            return JSONResponse({'code': 'not_found'}, status_code=404)
        index = settings.frontend_dir / 'index.html'
        if not index.exists():
            return JSONResponse({'code': 'frontend_not_built'}, status_code=503)
        return FileResponse(index, headers={'Cache-Control': 'no-cache'})
    # Explicit Alembic migrations only; starting the server never mutates schema.
    return application


app = create_app()
