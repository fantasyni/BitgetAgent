"""API tests for the strategy chat-session binding endpoint."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bitget_agent.services.auth.deps import get_current_user_id


def test_create_strategy_chat_session_returns_binding(
    test_user,
) -> None:
    from bitget_agent.api.v1.strategy import get_strategy_chat_service, router

    user_id = UUID(test_user["user_id"])
    strategy_id = uuid4()
    chat_session_id = uuid4()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    client = TestClient(app)

    service = MagicMock()
    service.get_or_create_chat_session = AsyncMock(
        return_value=SimpleNamespace(
            strategy_id=strategy_id,
            chat_session_id=chat_session_id,
            created=True,
        )
    )

    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_strategy_chat_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/strategies/{strategy_id}/chat-session",
            headers=test_user["auth_header"],
        )
    finally:
        app.dependency_overrides.pop(get_current_user_id, None)
        app.dependency_overrides.pop(get_strategy_chat_service, None)

    assert response.status_code == 200
    assert response.json() == {
        "strategy_id": str(strategy_id),
        "chat_session_id": str(chat_session_id),
        "created": True,
    }
    service.get_or_create_chat_session.assert_awaited_once_with(strategy_id, user_id)


def test_create_strategy_chat_session_returns_404_when_strategy_missing(
    test_user,
) -> None:
    from bitget_agent.api.v1.strategy import get_strategy_chat_service, router

    user_id = UUID(test_user["user_id"])
    strategy_id = uuid4()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    client = TestClient(app)

    service = MagicMock()
    service.get_or_create_chat_session = AsyncMock(return_value=None)

    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_strategy_chat_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/strategies/{strategy_id}/chat-session",
            headers=test_user["auth_header"],
        )
    finally:
        app.dependency_overrides.pop(get_current_user_id, None)
        app.dependency_overrides.pop(get_strategy_chat_service, None)

    assert response.status_code == 404
    assert response.json() == {"detail": "Strategy not found"}


def test_apply_strategy_code_proposal_returns_updated_payload(
    test_user,
) -> None:
    from bitget_agent.api.v1.strategy import get_strategy_chat_service, router

    user_id = UUID(test_user["user_id"])
    strategy_id = uuid4()
    proposal_id = uuid4()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    client = TestClient(app)

    proposal = SimpleNamespace(
        id=proposal_id,
        strategy_id=strategy_id,
        chat_session_id=uuid4(),
        title="Revision 4",
        summary="Adds volatility filter",
        proposed_code="class VolatilityFilteredStrategy: pass",
        status="applied",
    )
    strategy = SimpleNamespace(
        id=strategy_id,
        title="Volatility Filter",
        description="Use ATR filter before entries.",
        backtest_return_pct=None,
        live_return_pct=None,
        backtest_max_drawdown_pct=None,
        live_max_drawdown_pct=None,
        total_trades=0,
        strategy_code="class VolatilityFilteredStrategy: pass",
        market_type="contract",
        execution_mode="signal_only",
        user_config_json=None,
        created_at=None,
        updated_at=None,
    )

    service = MagicMock()
    service.apply_strategy_code_proposal = AsyncMock(
        return_value=SimpleNamespace(strategy=strategy, proposal=proposal)
    )

    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_strategy_chat_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/strategies/{strategy_id}/code-proposals/{proposal_id}/apply",
            headers=test_user["auth_header"],
        )
    finally:
        app.dependency_overrides.pop(get_current_user_id, None)
        app.dependency_overrides.pop(get_strategy_chat_service, None)

    assert response.status_code == 200
    assert response.json() == {
        "strategy": {
            "id": str(strategy_id),
            "title": "Volatility Filter",
            "description": "Use ATR filter before entries.",
            "backtest_return_pct": None,
            "live_return_pct": None,
            "backtest_max_drawdown_pct": None,
            "live_max_drawdown_pct": None,
            "total_trades": 0,
            "strategy_code": "class VolatilityFilteredStrategy: pass",
            "market_type": "contract",
            "execution_mode": "signal_only",
            "user_config_json": None,
            "created_at": "",
            "updated_at": "",
        },
        "proposal": {
            "id": str(proposal_id),
            "strategy_id": str(strategy_id),
            "chat_session_id": str(proposal.chat_session_id),
            "title": "Revision 4",
            "summary": "Adds volatility filter",
            "proposed_code": "class VolatilityFilteredStrategy: pass",
            "status": "applied",
        },
    }
    service.apply_strategy_code_proposal.assert_awaited_once_with(
        strategy_id=strategy_id,
        proposal_id=proposal_id,
        user_id=user_id,
    )


def test_apply_strategy_code_proposal_returns_404_when_missing(
    test_user,
) -> None:
    from bitget_agent.api.v1.strategy import get_strategy_chat_service, router

    user_id = UUID(test_user["user_id"])
    strategy_id = uuid4()
    proposal_id = uuid4()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    client = TestClient(app)

    service = MagicMock()
    service.apply_strategy_code_proposal = AsyncMock(return_value=None)

    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_strategy_chat_service] = lambda: service
    try:
        response = client.post(
            f"/api/v1/strategies/{strategy_id}/code-proposals/{proposal_id}/apply",
            headers=test_user["auth_header"],
        )
    finally:
        app.dependency_overrides.pop(get_current_user_id, None)
        app.dependency_overrides.pop(get_strategy_chat_service, None)

    assert response.status_code == 404
    assert response.json() == {"detail": "Strategy or proposal not found"}
