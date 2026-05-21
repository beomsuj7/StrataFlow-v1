#!/usr/bin/env python3
"""
Database Schema Validation Script
Tests the database connection and validates that all tables were created correctly
"""

import os
import sys
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime

# Colors for output
class Colors:
    GREEN = '\033[0;32m'
    RED = '\033[0;31m'
    YELLOW = '\033[1;33m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'  # No Color

def print_header(text):
    print(f"\n{Colors.BLUE}{'='*60}{Colors.NC}")
    print(f"{Colors.BLUE}{text}{Colors.NC}")
    print(f"{Colors.BLUE}{'='*60}{Colors.NC}\n")

def print_success(text):
    print(f"{Colors.GREEN}[OK] {text}{Colors.NC}")

def print_error(text):
    print(f"{Colors.RED}[FAIL] {text}{Colors.NC}")

def print_info(text):
    print(f"{Colors.YELLOW}ℹ {text}{Colors.NC}")

def get_database_url():
    """Get database URL from environment"""
    if os.getenv('DATABASE_URL'):
        return os.environ['DATABASE_URL']
    db_user = os.environ.get('DB_USER', 'trading_user')
    db_pass = os.environ['DB_PASSWORD']
    db_host = os.environ.get('DB_HOST', 'localhost')
    db_port = os.environ.get('DB_PORT', '5432')
    db_name = os.environ.get('DB_NAME', 'trading_db')
    return f'postgresql://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}'

def test_connection():
    """Test database connection"""
    print_header("Testing Database Connection")
    
    try:
        db_url = get_database_url()
        print_info(f"Connecting to database...")
        
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor()
        
        # Test query
        cursor.execute("SELECT version();")
        result = cursor.fetchone()
        
        if result and len(result) > 0:
            version = result[0]
            print_success("Database connection successful")
            print_info(f"PostgreSQL version: {version.split(',')[0]}")
        else:
            print_error("Database query returned no results")
            return False
        
        cursor.close()
        conn.close()
        return True
        
    except Exception as e:
        print_error(f"Database connection failed: {e}")
        return False

def test_tables():
    """Test that all required tables exist"""
    print_header("Validating Database Tables")
    
    required_tables = [
        'accounts',
        'balance_history',
        'strategies',
        'positions',
        'orders',
        'trades',
        'candles_3min',
        'audit_log',
        'idempotency_keys',
        'crawler_logs'
    ]
    
    try:
        db_url = get_database_url()
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        # Get all tables
        cursor.execute("""
            SELECT tablename 
            FROM pg_tables 
            WHERE schemaname = 'public'
            ORDER BY tablename;
        """)
        
        existing_tables = [row['tablename'] for row in cursor.fetchall()]
        
        print_info(f"Found {len(existing_tables)} tables in database\n")
        
        all_present = True
        for table in required_tables:
            if table in existing_tables:
                print_success(f"Table '{table}' exists")
            else:
                print_error(f"Table '{table}' is missing!")
                all_present = False
        
        # Check for views
        cursor.execute("""
            SELECT viewname 
            FROM pg_views 
            WHERE schemaname = 'public'
            ORDER BY viewname;
        """)
        
        views = [row['viewname'] for row in cursor.fetchall()]
        
        if views:
            print_info(f"\nFound {len(views)} views:")
            for view in views:
                print_success(f"View '{view}' exists")
        
        cursor.close()
        conn.close()
        
        return all_present
        
    except Exception as e:
        print_error(f"Table validation failed: {e}")
        return False

def test_table_structure():
    """Test table structure and columns"""
    print_header("Validating Table Structures")
    
    try:
        db_url = get_database_url()
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        # Check candles_3min table structure (TimescaleDB hypertable)
        cursor.execute("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name = 'candles_3min'
            ORDER BY ordinal_position;
        """)
        
        columns = cursor.fetchall()
        required_columns = ['symbol', 'time', 'open', 'close', 'volume']
        
        print_info("Checking candles_3min table structure:")
        for col in required_columns:
            if any(c['column_name'] == col for c in columns):
                print_success(f"  Column '{col}' present")
            else:
                print_error(f"  Column '{col}' missing!")
        
        # Check trades table structure
        cursor.execute("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name = 'trades'
            ORDER BY ordinal_position;
        """)
        
        columns = cursor.fetchall()
        required_columns = ['symbol', 'executed_at', 'price', 'quantity', 'side']
        
        print_info("\nChecking trades table structure:")
        for col in required_columns:
            if any(c['column_name'] == col for c in columns):
                print_success(f"  Column '{col}' present")
            else:
                print_error(f"  Column '{col}' missing!")
        
        # Check accounts table structure
        cursor.execute("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name = 'accounts'
            ORDER BY ordinal_position;
        """)
        
        columns = cursor.fetchall()
        required_columns = ['account_number', 'account_name', 'initial_balance', 'is_real']
        
        print_info("\nChecking accounts table structure:")
        for col in required_columns:
            if any(c['column_name'] == col for c in columns):
                print_success(f"  Column '{col}' present")
            else:
                print_error(f"  Column '{col}' missing!")
        
        cursor.close()
        conn.close()
        
        return True
        
    except Exception as e:
        print_error(f"Table structure validation failed: {e}")
        return False

def test_insert_and_query():
    """Test basic insert and query operations"""
    print_header("Testing Insert and Query Operations")
    
    try:
        db_url = get_database_url()
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor()
        
        # Test audit log insert
        print_info("Testing audit_log insert...")
        cursor.execute("""
            INSERT INTO audit_log (table_name, operation, record_id)
            VALUES ('test_table', 'INSERT', 123)
            RETURNING id;
        """)
        log_id = cursor.fetchone()[0]
        conn.commit()
        print_success(f"Log inserted with ID: {log_id}")
        
        # Test query
        print_info("Testing query...")
        cursor.execute("""
            SELECT * FROM audit_log WHERE id = %s;
        """, (log_id,))
        result = cursor.fetchone()
        print_success(f"Query successful, retrieved log ID: {result[0]}")
        
        # Clean up test data
        cursor.execute("DELETE FROM audit_log WHERE id = %s;", (log_id,))
        conn.commit()
        print_success("Test data cleaned up")
        
        cursor.close()
        conn.close()
        
        return True
        
    except Exception as e:
        print_error(f"Insert/query test failed: {e}")
        return False

def test_functions():
    """Test database functions and triggers"""
    print_header("Testing Database Functions and Triggers")
    
    try:
        db_url = get_database_url()
        conn = psycopg2.connect(db_url)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        # Check if triggers exist
        cursor.execute("""
            SELECT trigger_name, event_object_table 
            FROM information_schema.triggers 
            WHERE trigger_schema = 'public'
            ORDER BY trigger_name;
        """)
        
        triggers = cursor.fetchall()
        
        if triggers:
            print_success(f"Found {len(triggers)} database triggers:")
            for trigger in triggers:
                print_success(f"  Trigger '{trigger['trigger_name']}' on table '{trigger['event_object_table']}'")
        else:
            print_info("No custom triggers found (this is acceptable)")
        
        # Check TimescaleDB extension
        cursor.execute("""
            SELECT extname, extversion 
            FROM pg_extension 
            WHERE extname = 'timescaledb';
        """)
        
        result = cursor.fetchone()
        if result:
            print_success(f"TimescaleDB extension installed (version: {result['extversion']})")
        else:
            print_error("TimescaleDB extension not found!")
        
        # Check hypertables
        cursor.execute("""
            SELECT hypertable_name 
            FROM timescaledb_information.hypertables;
        """)
        
        hypertables = cursor.fetchall()
        if hypertables:
            print_success(f"Found {len(hypertables)} TimescaleDB hypertables:")
            for ht in hypertables:
                print_success(f"  Hypertable '{ht['hypertable_name']}'")
        else:
            print_error("No TimescaleDB hypertables found!")
        
        cursor.close()
        conn.close()
        
        return True
        
    except Exception as e:
        print_error(f"Function test failed: {e}")
        return False

def main():
    """Main validation function"""
    print_header("Database Schema Validation")
    print_info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    results = {
        'connection': test_connection(),
        'tables': test_tables(),
        'structure': test_table_structure(),
        'operations': test_insert_and_query(),
        'functions': test_functions()
    }
    
    print_header("Validation Summary")
    
    for test_name, result in results.items():
        status = "PASSED" if result else "FAILED"
        color = Colors.GREEN if result else Colors.RED
        print(f"{color}{test_name.upper()}: {status}{Colors.NC}")
    
    all_passed = all(results.values())
    
    print()
    if all_passed:
        print_success("All validation tests passed! [OK]")
        return 0
    else:
        print_error("Some validation tests failed! [FAIL]")
        return 1

if __name__ == "__main__":
    sys.exit(main())
