"""
Pytest configuration file for Fixed_Transfer_Flow_v2
"""
import pytest
import asyncio


@pytest.fixture(scope="session")
def event_loop_policy():
    """Set event loop policy for Windows."""
    if hasattr(asyncio, 'WindowsSelectorEventLoopPolicy'):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    return asyncio.get_event_loop_policy()


def pytest_configure(config):
    """Configure pytest."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as an async test"
    )
