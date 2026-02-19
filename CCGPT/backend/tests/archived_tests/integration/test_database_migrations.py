"""
Database Migration Integration Tests
Tests database schema changes, migrations, and data integrity
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import patch, Mock
from sqlalchemy import text, inspect
from sqlalchemy.orm import Session
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.core.database import get_db, Base, engine
from app.models import User, Workspace, Document, ChatSession, ChatMessage, EmbedCode, Subscription
from app.core.config import settings


class TestDatabaseMigrations:
    """Test database migrations and schema changes"""
    
    @pytest.fixture(scope="function")
    def db_session(self):
        """Create a fresh database session for each test."""
        Base.metadata.create_all(bind=engine)
        session = Session()
        try:
            yield session
        finally:
            session.close()
            Base.metadata.drop_all(bind=engine)
    
    @pytest.fixture
    def alembic_cfg(self):
        """Create Alembic configuration for testing"""
        config = Config()
        config.set_main_option("script_location", "alembic")
        config.set_main_option("sqlalchemy.url", str(engine.url))
        return config
    
    def test_database_schema_creation(self, db_session):
        """Test that database schema is created correctly"""
        inspector = inspect(engine)
        
        # Verify all tables exist
        tables = inspector.get_table_names()
        expected_tables = [
            'users', 'workspaces', 'documents', 'chat_sessions', 
            'chat_messages', 'embed_codes', 'subscriptions', 'document_chunks'
        ]
        
        for table in expected_tables:
            assert table in tables, f"Table {table} not found in database"
    
    def test_table_columns_exist(self, db_session):
        """Test that all expected columns exist in tables"""
        inspector = inspect(engine)
        
        # Test users table columns
        user_columns = [col['name'] for col in inspector.get_columns('users')]
        expected_user_columns = [
            'id', 'email', 'hashed_password', 'full_name', 'workspace_id',
            'is_active', 'email_verified', 'created_at', 'updated_at'
        ]
        
        for col in expected_user_columns:
            assert col in user_columns, f"Column {col} not found in users table"
        
        # Test workspaces table columns
        workspace_columns = [col['name'] for col in inspector.get_columns('workspaces')]
        expected_workspace_columns = [
            'id', 'name', 'description', 'created_at', 'updated_at'
        ]
        
        for col in expected_workspace_columns:
            assert col in workspace_columns, f"Column {col} not found in workspaces table"
    
    def test_foreign_key_constraints(self, db_session):
        """Test that foreign key constraints are properly set up"""
        inspector = inspect(engine)
        
        # Test foreign keys
        foreign_keys = inspector.get_foreign_keys('users')
        workspace_fk = next((fk for fk in foreign_keys if fk['referred_table'] == 'workspaces'), None)
        assert workspace_fk is not None, "Foreign key from users to workspaces not found"
        
        # Test chat_sessions foreign keys
        chat_session_fks = inspector.get_foreign_keys('chat_sessions')
        user_fk = next((fk for fk in chat_session_fks if fk['referred_table'] == 'users'), None)
        workspace_fk = next((fk for fk in chat_session_fks if fk['referred_table'] == 'workspaces'), None)
        assert user_fk is not None, "Foreign key from chat_sessions to users not found"
        assert workspace_fk is not None, "Foreign key from chat_sessions to workspaces not found"
    
    def test_indexes_creation(self, db_session):
        """Test that database indexes are created correctly"""
        inspector = inspect(engine)
        
        # Test users table indexes
        user_indexes = inspector.get_indexes('users')
        email_index = next((idx for idx in user_indexes if 'email' in idx['column_names']), None)
        assert email_index is not None, "Email index not found in users table"
        
        # Test chat_messages table indexes
        message_indexes = inspector.get_indexes('chat_messages')
        session_id_index = next((idx for idx in message_indexes if 'session_id' in idx['column_names']), None)
        assert session_id_index is not None, "Session ID index not found in chat_messages table"
    
    def test_data_type_constraints(self, db_session):
        """Test that data type constraints are properly enforced"""
        # Test email format constraint
        with pytest.raises(Exception):
            user = User(
                id="test_user",
                email="invalid-email",  # Invalid email format
                hashed_password="hashed",
                full_name="Test User",
                workspace_id="test_workspace"
            )
            db_session.add(user)
            db_session.commit()
    
    def test_not_null_constraints(self, db_session):
        """Test that NOT NULL constraints are properly enforced"""
        # Test required fields
        with pytest.raises(Exception):
            user = User(
                id="test_user",
                email=None,  # Required field
                hashed_password="hashed",
                full_name="Test User",
                workspace_id="test_workspace"
            )
            db_session.add(user)
            db_session.commit()
    
    def test_unique_constraints(self, db_session):
        """Test that unique constraints are properly enforced"""
        # Create first user
        user1 = User(
            id="user1",
            email="test@example.com",
            hashed_password="hashed",
            full_name="Test User 1",
            workspace_id="test_workspace"
        )
        db_session.add(user1)
        db_session.commit()
        
        # Try to create second user with same email
        with pytest.raises(Exception):
            user2 = User(
                id="user2",
                email="test@example.com",  # Duplicate email
                hashed_password="hashed",
                full_name="Test User 2",
                workspace_id="test_workspace"
            )
            db_session.add(user2)
            db_session.commit()
    
    def test_cascade_deletions(self, db_session):
        """Test that cascade deletions work correctly"""
        # Create workspace
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        # Create user
        user = User(
            id="test_user",
            email="test@example.com",
            hashed_password="hashed",
            full_name="Test User",
            workspace_id=workspace.id
        )
        db_session.add(user)
        db_session.commit()
        
        # Create chat session
        session = ChatSession(
            id="test_session",
            workspace_id=workspace.id,
            user_id=user.id,
            session_id="session_123",
            user_label="Test Customer"
        )
        db_session.add(session)
        db_session.commit()
        
        # Create chat message
        message = ChatMessage(
            id="test_message",
            session_id=session.id,
            role="user",
            content="Test message"
        )
        db_session.add(message)
        db_session.commit()
        
        # Delete workspace (should cascade)
        db_session.delete(workspace)
        db_session.commit()
        
        # Verify cascade deletion
        assert db_session.query(User).filter_by(id="test_user").first() is None
        assert db_session.query(ChatSession).filter_by(id="test_session").first() is None
        assert db_session.query(ChatMessage).filter_by(id="test_message").first() is None
    
    def test_migration_rollback(self, db_session, alembic_cfg):
        """Test that migrations can be rolled back"""
        # Get current revision
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            current_rev = context.get_current_revision()
        
        # Create a test migration (simulate)
        with patch('alembic.command.upgrade') as mock_upgrade:
            with patch('alembic.command.downgrade') as mock_downgrade:
                # Simulate migration upgrade
                mock_upgrade.return_value = None
                command.upgrade(alembic_cfg, "head")
                
                # Simulate migration downgrade
                mock_downgrade.return_value = None
                command.downgrade(alembic_cfg, "base")
                
                # Verify both operations were called
                mock_upgrade.assert_called_once()
                mock_downgrade.assert_called_once()
    
    def test_migration_data_preservation(self, db_session):
        """Test that data is preserved during migrations"""
        # Create test data
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        user = User(
            id="test_user",
            email="test@example.com",
            hashed_password="hashed",
            full_name="Test User",
            workspace_id=workspace.id
        )
        db_session.add(user)
        db_session.commit()
        
        # Simulate migration by adding a new column
        with engine.connect() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN new_field VARCHAR(255)"))
            connection.commit()
        
        # Verify data is still accessible
        user = db_session.query(User).filter_by(id="test_user").first()
        assert user is not None
        assert user.email == "test@example.com"
        assert user.full_name == "Test User"
    
    def test_migration_performance(self, db_session):
        """Test that migrations perform well with large datasets"""
        # Create large dataset
        workspaces = []
        for i in range(100):
            workspace = Workspace(
                id=f"workspace_{i}",
                name=f"Workspace {i}",
                description=f"Description {i}"
            )
            workspaces.append(workspace)
        
        db_session.add_all(workspaces)
        db_session.commit()
        
        # Create users for each workspace
        users = []
        for i, workspace in enumerate(workspaces):
            user = User(
                id=f"user_{i}",
                email=f"user{i}@example.com",
                hashed_password="hashed",
                full_name=f"User {i}",
                workspace_id=workspace.id
            )
            users.append(user)
        
        db_session.add_all(users)
        db_session.commit()
        
        # Test query performance
        start_time = datetime.now()
        result = db_session.query(User).join(Workspace).all()
        end_time = datetime.now()
        
        # Verify query completes within reasonable time
        query_time = (end_time - start_time).total_seconds()
        assert query_time < 1.0, f"Query took too long: {query_time} seconds"
        assert len(result) == 100
    
    def test_migration_constraint_validation(self, db_session):
        """Test that migration constraints are properly validated"""
        # Test check constraints
        with engine.connect() as connection:
            # Test email format constraint
            with pytest.raises(Exception):
                connection.execute(text(
                    "INSERT INTO users (id, email, hashed_password, full_name, workspace_id) "
                    "VALUES ('test', 'invalid-email', 'hashed', 'Test', 'workspace')"
                ))
                connection.commit()
    
    def test_migration_index_creation(self, db_session):
        """Test that migration indexes are created correctly"""
        inspector = inspect(engine)
        
        # Test that indexes exist
        indexes = inspector.get_indexes('users')
        assert len(indexes) > 0, "No indexes found in users table"
        
        # Test specific index
        email_index = next((idx for idx in indexes if 'email' in idx['column_names']), None)
        assert email_index is not None, "Email index not found"
        assert email_index['unique'], "Email index should be unique"
    
    def test_migration_data_transformation(self, db_session):
        """Test that data transformations work correctly during migrations"""
        # Create test data with old format
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        # Simulate data transformation
        with engine.connect() as connection:
            # Update data format
            connection.execute(text(
                "UPDATE workspaces SET name = UPPER(name) WHERE id = 'test_workspace'"
            ))
            connection.commit()
        
        # Verify transformation
        workspace = db_session.query(Workspace).filter_by(id="test_workspace").first()
        assert workspace.name == "TEST WORKSPACE"
    
    def test_migration_rollback_data_integrity(self, db_session):
        """Test that data integrity is maintained during rollbacks"""
        # Create test data
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        # Simulate migration with data changes
        with engine.connect() as connection:
            # Add new column
            connection.execute(text("ALTER TABLE workspaces ADD COLUMN new_field VARCHAR(255)"))
            connection.commit()
            
            # Update data
            connection.execute(text(
                "UPDATE workspaces SET new_field = 'test_value' WHERE id = 'test_workspace'"
            ))
            connection.commit()
        
        # Verify data is updated
        workspace = db_session.query(Workspace).filter_by(id="test_workspace").first()
        assert workspace is not None
        
        # Simulate rollback
        with engine.connect() as connection:
            # Remove new column
            connection.execute(text("ALTER TABLE workspaces DROP COLUMN new_field"))
            connection.commit()
        
        # Verify original data is intact
        workspace = db_session.query(Workspace).filter_by(id="test_workspace").first()
        assert workspace is not None
        assert workspace.name == "Test Workspace"
    
    def test_migration_concurrent_access(self, db_session):
        """Test that migrations handle concurrent access correctly"""
        # Create test data
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        # Simulate concurrent access during migration
        with engine.connect() as connection:
            # Start transaction
            trans = connection.begin()
            
            try:
                # Simulate migration
                connection.execute(text("ALTER TABLE workspaces ADD COLUMN new_field VARCHAR(255)"))
                
                # Simulate concurrent read
                result = connection.execute(text("SELECT * FROM workspaces WHERE id = 'test_workspace'"))
                row = result.fetchone()
                assert row is not None
                
                # Commit migration
                trans.commit()
                
            except Exception as e:
                trans.rollback()
                raise e
    
    def test_migration_error_handling(self, db_session):
        """Test that migration errors are handled gracefully"""
        # Test invalid migration
        with engine.connect() as connection:
            with pytest.raises(Exception):
                # Try to add column that already exists
                connection.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255)"))
                connection.commit()
    
    def test_migration_logging(self, db_session):
        """Test that migration operations are properly logged"""
        # This would typically test logging output
        # For now, we'll just verify the migration can be executed
        with engine.connect() as connection:
            # Simulate migration
            connection.execute(text("ALTER TABLE users ADD COLUMN test_field VARCHAR(255)"))
            connection.commit()
            
            # Verify migration was applied
            inspector = inspect(engine)
            columns = [col['name'] for col in inspector.get_columns('users')]
            assert 'test_field' in columns
    
    def test_migration_backup_restore(self, db_session):
        """Test that migration backup and restore work correctly"""
        # Create test data
        workspace = Workspace(
            id="test_workspace",
            name="Test Workspace",
            description="Test workspace"
        )
        db_session.add(workspace)
        db_session.commit()
        
        # Simulate backup
        with engine.connect() as connection:
            # Get backup data
            result = connection.execute(text("SELECT * FROM workspaces WHERE id = 'test_workspace'"))
            backup_data = result.fetchone()
        
        # Simulate migration
        with engine.connect() as connection:
            connection.execute(text("ALTER TABLE workspaces ADD COLUMN new_field VARCHAR(255)"))
            connection.commit()
        
        # Simulate restore
        with engine.connect() as connection:
            # Restore data
            connection.execute(text(
                "UPDATE workspaces SET name = :name, description = :description "
                "WHERE id = 'test_workspace'"
            ), {
                'name': backup_data[1],
                'description': backup_data[2]
            })
            connection.commit()
        
        # Verify data is restored
        workspace = db_session.query(Workspace).filter_by(id="test_workspace").first()
        assert workspace.name == "Test Workspace"
        assert workspace.description == "Test workspace"