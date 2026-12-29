import os


def pytest_sessionstart(session):
    # Unit tests use fake retrieval data and should never send traces externally.
    os.environ["LANGSMITH_TRACING"] = "false"
