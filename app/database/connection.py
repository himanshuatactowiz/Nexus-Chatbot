"""MongoDB connection management."""

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings


class MongoConnectionError(Exception):
    """Raised when connecting to or pinging MongoDB fails."""


class MongoDatabase:
    """Manages a PyMongo client and provides access to the configured database."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        timeout_ms: int = 5000,
    ) -> None:
        self.uri = uri if uri is not None else settings.mongodb_uri
        self.db_name = db_name if db_name is not None else settings.mongodb_db_name
        self.timeout_ms = timeout_ms
        self._client: MongoClient | None = None

    def connect(self) -> MongoClient:
        """Create (or return) the PyMongo client."""
        if not self.uri:
            raise MongoConnectionError("MONGODB_URI is not configured.")
        if self._client is None:
            self._client = MongoClient(
                self.uri,
                serverSelectionTimeoutMS=self.timeout_ms,
            )
        return self._client

    def get_database(self) -> Database:
        """Return the configured MongoDB database instance."""
        if not self.db_name:
            raise MongoConnectionError("MONGODB_DB_NAME is not configured.")
        client = self.connect()
        return client[self.db_name]

    def ping(self) -> bool:
        """Return True if the MongoDB server responds to a ping command."""
        try:
            client = self.connect()
            client.admin.command("ping")
            return True
        except (PyMongoError, MongoConnectionError):
            return False

    def close(self) -> None:
        """Close the underlying PyMongo client if open."""
        if self._client is not None:
            self._client.close()
            self._client = None
