import os
import psycopg2
import pandas as pd
import io
import time
import threading
import requests
import json
import re
import sqlite3
from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, session
from urllib.parse import urlparse, quote
from sqlalchemy import create_engine, text
import numpy as np
from datetime import datetime
import pymysql
from flask_login import login_required, current_user

# Correct blueprint name and template folder
database_tool_bp = Blueprint('database_tool', __name__, template_folder='templates')

# Database configurations - will be loaded from JSON file
DB_CONFIGS = {}
DB_CONFIG_FILE = "database_configs.json"

# Local SQLite3 for activity logs
ACTIVITY_DB_PATH = "activity_logs.db"

# Database configurations with multiple database types
DB_CONFIGS = {
    "Primary DB": {
        "type": "postgresql",
        "host": "43.243.79.40",
        "port": 5432,
        "database": "postgres",
        "user": "postgres",
        "password": "Sa@123"
    }
}

# Local SQLite3 for user management
USER_DB_PATH = "users.db"

# Store import progress globally
import_progress = {}

def init_user_db():
    """Initialize SQLite database for user management"""
    conn = sqlite3.connect(USER_DB_PATH)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Activity logs table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT NOT NULL,
            details TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Create default admin user if not exists
    cursor.execute("SELECT COUNT(*) FROM users WHERE username = 'admin'")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
            ('admin', 'admin@example.com', 'admin123')
        )
    
    conn.commit()
    conn.close()

@database_tool_bp.route('/')
@login_required
def database_index():
    """Main database tool page - serves the combined template"""
    username = current_user.username
    return render_template('modules/database_tool.html', username=username)

@database_tool_bp.route('/sql-console')
@login_required
def sql_console_redirect():
    """Redirect to main page with SQL console focus"""
    return redirect(url_for('database_tool.database_index'))

@database_tool_bp.route('/data-import')
@login_required
def data_import_redirect():
    """Redirect to main page with data import focus"""
    return redirect(url_for('database_tool.database_index'))

def get_sqlalchemy_engine(db_name):
    """Create and return a SQLAlchemy engine for specific DB"""
    if db_name not in DB_CONFIGS:
        return None
    
    config = DB_CONFIGS[db_name]
    try:
        if config["type"] == "postgresql":
            encoded_password = quote(config['password'], safe='')
            connection_string = f"postgresql://{config['user']}:{encoded_password}@{config['host']}:{config['port']}/{config['database']}"
        elif config["type"] == "mysql":
            connection_string = f"mysql+pymysql://{config['user']}:{config['password']}@{config['host']}:{config['port']}/{config['database']}"
        elif config["type"] == "sqlite":
            connection_string = f"sqlite:///{config['database']}"
        else:
            # Default to PostgreSQL
            encoded_password = quote(config['password'], safe='')
            connection_string = f"postgresql://{config['user']}:{encoded_password}@{config['host']}:{config['port']}/{config['database']}"
        
        engine = create_engine(connection_string)
        return engine
    except Exception as e:
        print(f"❌ Error creating SQLAlchemy engine for {db_name}: {e}")
        return None

def get_db_connection(db_name):
    """Create and return a database connection for specific DB"""
    if db_name not in DB_CONFIGS:
        return None
    
    config = DB_CONFIGS[db_name]
    try:
        if config["type"] == "postgresql":
            conn = psycopg2.connect(
                host=config["host"],
                port=int(config["port"]),  # Convert to int
                database=config["database"],
                user=config["user"],
                password=config["password"]
            )
        elif config["type"] == "mysql":
            conn = pymysql.connect(
                host=config["host"],
                port=int(config["port"]),  # Convert to int
                database=config["database"],
                user=config["user"],
                password=config["password"]
            )
        elif config["type"] == "sqlite":
            conn = sqlite3.connect(config["database"])
        else:
            # Default to PostgreSQL
            conn = psycopg2.connect(
                host=config["host"],
                port=int(config["port"]),  # Convert to int
                database=config["database"],
                user=config["user"],
                password=config["password"]
            )
        
        return conn
    except Exception as e:
        print(f"❌ Error connecting to database {db_name}: {e}")
        return None

def check_db_connection(db_name):
    """Check if database connection is successful"""
    conn = get_db_connection(db_name)
    if conn:
        conn.close()
        return True
    return False

def get_all_tables(db_name):
    """Get all table names from the specific database"""
    conn = get_db_connection(db_name)
    if not conn:
        return []
    
    try:
        if DB_CONFIGS[db_name]["type"] == "postgresql":
            cursor = conn.cursor()
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name;
            """)
            tables = [row[0] for row in cursor.fetchall()]
            cursor.close()
        elif DB_CONFIGS[db_name]["type"] == "mysql":
            cursor = conn.cursor()
            cursor.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE()
                ORDER BY table_name;
            """)
            tables = [row[0] for row in cursor.fetchall()]
            cursor.close()
        elif DB_CONFIGS[db_name]["type"] == "sqlite":
            cursor = conn.cursor()
            cursor.execute("""
                SELECT name 
                FROM sqlite_master 
                WHERE type='table'
                ORDER BY name;
            """)
            tables = [row[0] for row in cursor.fetchall()]
            cursor.close()
        else:
            tables = []
        
        conn.close()
        return tables
    except Exception as e:
        print(f"❌ Error fetching tables from {db_name}: {e}")
        if conn:
            conn.close()
        return []

def get_table_columns_with_types(db_name, table_name):
    """Get column names and types for a specific table"""
    conn = get_db_connection(db_name)
    if not conn:
        return []
    
    try:
        if DB_CONFIGS[db_name]["type"] == "postgresql":
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = '{table_name}' 
                ORDER BY ordinal_position;
            """)
            columns = [{"name": row[0], "type": row[1]} for row in cursor.fetchall()]
            cursor.close()
        elif DB_CONFIGS[db_name]["type"] == "mysql":
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_name = '{table_name}' 
                AND table_schema = DATABASE()
                ORDER BY ordinal_position;
            """)
            columns = [{"name": row[0], "type": row[1]} for row in cursor.fetchall()]
            cursor.close()
        elif DB_CONFIGS[db_name]["type"] == "sqlite":
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = [{"name": row[1], "type": row[2]} for row in cursor.fetchall()]
            cursor.close()
        else:
            columns = []
        
        conn.close()
        return columns
    except Exception as e:
        print(f"Error fetching columns for {table_name}: {e}")
        if conn:
            conn.close()
        return []

def is_identity_column(db_name, table_name, column_name):
    """Check if a column is an identity/auto-increment column"""
    if db_name not in DB_CONFIGS:
        return False
    
    config = DB_CONFIGS[db_name]
    db_type = config["type"]
    conn = get_db_connection(db_name)
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        is_identity = False
        
        if db_type == "postgresql":
            cursor.execute("""
                SELECT attidentity
                FROM pg_attribute a
                JOIN pg_class c ON a.attrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                WHERE c.relname = %s
                AND n.nspname = 'public'
                AND a.attname = %s
                AND NOT a.attisdropped
            """, (table_name, column_name))
            result = cursor.fetchone()
            is_identity = result and result[0] in ('a', 'd')  # 'a' always, 'd' by default
        
        elif db_type == "mysql":
            cursor.execute(f"""
                SHOW COLUMNS FROM `{table_name}` LIKE '{column_name}'
            """)
            result = cursor.fetchone()
            # SHOW COLUMNS: Field, Type, Null, Key, Default, Extra (index 5 is Extra)
            is_identity = result and len(result) > 5 and result[5] == 'auto_increment'
        
        elif db_type == "sqlite":
            cursor.execute(f"PRAGMA table_info({table_name})")
            for row in cursor.fetchall():
                if row[1] == column_name and row[5] == 1:  # pk == 1 (autoincrement primary key)
                    is_identity = True
                    break
        
        cursor.close()
        conn.close()
        return is_identity
    
    except Exception as e:
        print(f"Error checking if {column_name} is identity in {table_name}: {e}")
        if conn:
            conn.close()
        return False

def execute_query(db_name, query):
    """Execute a SQL query on specific database and return results"""
    # Fix case sensitivity issues in the query
    fixed_query = fix_table_names_in_query(db_name, query)
    
    print(f"🔍 Original Query: {query}")  # Debug
    print(f"🔍 Fixed Query: {fixed_query}")  # Debug
    
    # For SELECT queries, use SQLAlchemy
    if fixed_query.strip().upper().startswith('SELECT'):
        engine = get_sqlalchemy_engine(db_name)
        if not engine:
            return {"error": f"Could not connect to database: {db_name}"}
        
        try:
            with engine.connect() as connection:
                df = pd.read_sql_query(text(fixed_query), connection)
            
            return {
                "success": True,
                "data": df.replace({np.nan: None}).to_dict('records'),
                "columns": list(df.columns),
                "row_count": len(df)
            }
        except Exception as e:
            return {"error": str(e)}
    else:
        # For non-SELECT queries, use direct connection
        conn = get_db_connection(db_name)
        if not conn:
            return {"error": f"Could not connect to database: {db_name}"}
        
        try:
            cursor = conn.cursor()
            cursor.execute(fixed_query)
            conn.commit()
            affected_rows = cursor.rowcount
            cursor.close()
            conn.close()
            return {
                "success": True,
                "message": f"Query executed successfully. {affected_rows} row(s) affected."
            }
        except Exception as e:
            if conn:
                conn.close()
            return {"error": str(e)}

def fix_table_names_in_query(db_name, query):
    """Fix table names in query to handle database case sensitivity"""
    if db_name not in DB_CONFIGS:
        return query
    
    config = DB_CONFIGS[db_name]
    tables = get_all_tables(db_name)
    fixed_query = query
    
    for table_name in tables:
        if config["type"] in ["mysql", "postgresql"]:
            # For MySQL/MariaDB and PostgreSQL, quote table names if they contain special characters or are case-sensitive
            if (table_name != table_name.lower() or 
                ' ' in table_name or 
                '-' in table_name or
                any(char in table_name for char in ['-', ' ', '.', ',', '(', ')', '/', '\\'])):
                
                if config["type"] == "mysql":
                    # MySQL/MariaDB uses backticks
                    pattern = r'\b' + re.escape(table_name) + r'\b'
                    fixed_query = re.sub(pattern, f'`{table_name}`', fixed_query)
                elif config["type"] == "postgresql":
                    # PostgreSQL uses double quotes
                    pattern = r'\b' + re.escape(table_name) + r'\b'
                    fixed_query = re.sub(pattern, f'"{table_name}"', fixed_query)
    
    return fixed_query

def fix_sql_syntax(query):
    """Attempt to fix common SQL syntax errors"""
    original_query = query.strip()
    fixed_query = original_query
    
    try:
        # Add semicolon if missing
        if not fixed_query.endswith(';'):
            fixed_query += ';'
        
        return fixed_query
    except Exception as e:
        return original_query

def update_import_progress(job_id, progress, message=""):
    """Update import progress for a specific job"""
    import_progress[job_id] = {
        "progress": progress,
        "message": message,
        "timestamp": time.time()
    }

def import_from_google_sheets(sheets_url):
    """Import data from Google Sheets URL with better error handling"""
    try:
        # Clean the URL
        if '/edit#' in sheets_url:
            sheets_url = sheets_url.split('/edit#')[0] + '/edit'
        if '/edit?' in sheets_url:
            sheets_url = sheets_url.split('/edit?')[0] + '/edit'
        
        # Extract sheet ID from URL
        if '/spreadsheets/d/' in sheets_url:
            sheet_id = sheets_url.split('/spreadsheets/d/')[1].split('/')[0]
        else:
            raise Exception("Invalid Google Sheets URL format")
        
        # Construct export URL
        csv_url = f'https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv'
        
        # Add headers to avoid 403 errors
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(csv_url, headers=headers, timeout=30)
        response.raise_for_status()
        
        # Check if we got a valid CSV
        content = response.text.strip()
        if not content or 'DOCTYPE html' in content or '<html' in content:
            raise Exception("Could not access Google Sheets data. Make sure the sheet is publicly accessible.")
        
        csv_data = io.StringIO(content)
        df = pd.read_csv(csv_data)
        
        if df.empty:
            raise Exception("The Google Sheets document appears to be empty")
        
        return df
    except requests.exceptions.RequestException as e:
        raise Exception(f"Failed to download from Google Sheets: {str(e)}")
    except Exception as e:
        raise Exception(f"Failed to import from Google Sheets: {str(e)}")

def log_activity(user_id, action, details=""):
    """Log user activity to SQLite database"""
    conn = sqlite3.connect(USER_DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
        (user_id, action, details)
    )
    conn.commit()
    conn.close()

# API Routes
@database_tool_bp.route('/api/get_tables/<db_name>')
@login_required
def get_tables(db_name):
    """Get tables for a specific database"""
    if not check_db_connection(db_name):
        return jsonify({"error": f"Could not connect to database: {db_name}", "tables": []})
    
    tables = get_all_tables(db_name)
    return jsonify({"tables": tables})

@database_tool_bp.route('/api/get_table_columns/<db_name>/<table_name>')
@login_required
def get_table_columns(db_name, table_name):
    """Get column names for a specific table"""
    columns = get_table_columns_with_types(db_name, table_name)
    return jsonify({"columns": columns})

@database_tool_bp.route('/api/test_connection/<db_name>')
@login_required
def test_connection(db_name):
    """Test database connection"""
    is_connected = check_db_connection(db_name)
    tables = get_all_tables(db_name) if is_connected else []
    
    return jsonify({
        "connected": is_connected,
        "tables": tables,
        "table_count": len(tables)
    })

@database_tool_bp.route('/api/execute_query', methods=['POST'])
@login_required
def execute_sql_query():
    """Execute SQL query from the console"""
    db_name = request.json.get('db_name', '')
    query = request.json.get('query', '')
    
    if not db_name or not query:
        return jsonify({"error": "Database and query are required"})
    
    start_time = time.time()
    result = execute_query(db_name, query)
    execution_time = round(time.time() - start_time, 3)
    
    # Log the query execution
    log_activity(current_user.id, 'query_execution', 
                f"Database: {db_name}, Query: {query[:100]}..., Time: {execution_time}s")
    
    if "data" in result:
        result["execution_time"] = execution_time
    
    return jsonify(result)

@database_tool_bp.route('/api/fix_sql', methods=['POST'])
@login_required
def fix_sql():
    """Fix SQL syntax errors"""
    query = request.json.get('query', '')
    if not query:
        return jsonify({"error": "No query provided"})
    
    try:
        fixed_query = fix_sql_syntax(query)
        return jsonify({
            "success": True,
            "original": query,
            "fixed": fixed_query,
            "changed": fixed_query != query
        })
    except Exception as e:
        return jsonify({"error": f"Failed to fix SQL: {str(e)}"})

@database_tool_bp.route('/api/download_excel', methods=['POST'])
@login_required
def download_excel():
    """Download query results as Excel file"""
    try:
        db_name = request.json.get('db_name', '')
        query = request.json.get('query', '')
        
        if not db_name or not query:
            return jsonify({"error": "Database and query are required"})
        
        result = execute_query(db_name, query)
        if "error" in result:
            return jsonify(result)
        
        # Create Excel file
        output = io.BytesIO()
        df = pd.DataFrame(result["data"])
        
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, sheet_name='Query Results', index=False)
        
        output.seek(0)
        
        log_activity(current_user.id, 'download_excel', f"Database: {db_name}")
        
        return send_file(
            output,
            as_attachment=True,
            download_name='query_results.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/import_csv', methods=['POST'])
@login_required
def import_csv():
    """Import CSV data into a table"""
    try:
        db_name = request.form.get('db_name')
        table_name = request.form.get('table_name')
        csv_file = request.files.get('csv_file')
        column_mapping = request.form.get('column_mapping', '{}')
        
        if not all([db_name, table_name, csv_file]):
            return jsonify({"error": "Database, table, and CSV file are required"})
        
        # Read the file content immediately before the thread starts
        csv_content = csv_file.read()
        csv_filename = csv_file.filename
        
        job_id = f"import_{int(time.time())}"
        update_import_progress(job_id, 0, "Starting import process...")
        
        def import_thread():
            try:
                update_import_progress(job_id, 10, "Reading CSV file...")
                
                # Create a file-like object from the stored content
                csv_file_obj = io.BytesIO(csv_content)
                
                # Read CSV from the file-like object
                df = pd.read_csv(csv_file_obj)
                df = df.replace({np.nan: None})
                df = df.dropna(how='all')
                total_rows = len(df)
                
                if total_rows == 0:
                    update_import_progress(job_id, 0, "No valid data rows found in CSV")
                    return
                
                if column_mapping:
                    try:
                        mapping_dict = json.loads(column_mapping)
                        if mapping_dict:
                            df = df.rename(columns=mapping_dict)
                    except json.JSONDecodeError as e:
                        update_import_progress(job_id, 0, f"Error parsing column mapping: {str(e)}")
                        return
                
                # Exclude identity/auto-increment columns
                try:
                    columns_info = get_table_columns_with_types(db_name, table_name)
                    identity_columns = []
                    for col_info in columns_info:
                        if is_identity_column(db_name, table_name, col_info['name']):
                            identity_columns.append(col_info['name'])
                    for col in identity_columns:
                        if col in df.columns:
                            df = df.drop(columns=col)
                            print(f"Dropped identity column: {col}")
                except Exception as e:
                    print(f"Warning: Could not determine identity columns: {e}")
                
                update_import_progress(job_id, 30, "Connecting to database...")
                
                # Use SQLAlchemy for better compatibility
                engine = get_sqlalchemy_engine(db_name)
                if not engine:
                    update_import_progress(job_id, 0, f"Error: Could not connect to database {db_name}")
                    return
                
                update_import_progress(job_id, 50, f"Importing {total_rows} rows...")
                
                # Import data in chunks to handle large files
                chunk_size = 1000
                imported_rows = 0
                
                for i in range(0, len(df), chunk_size):
                    chunk = df[i:i + chunk_size]
                    chunk.to_sql(table_name, engine, if_exists='append', index=False, method='multi')
                    imported_rows += len(chunk)
                    
                    # Update progress
                    progress = 50 + (imported_rows / total_rows) * 45
                    update_import_progress(job_id, int(progress), f"Imported {imported_rows}/{total_rows} rows...")
                
                engine.dispose()
                update_import_progress(job_id, 100, f"Successfully imported {total_rows} rows into {table_name}")
                
                log_activity(current_user.id, 'csv_import', f"Database: {db_name}, Table: {table_name}, Rows: {total_rows}")
                
            except Exception as e:
                error_msg = f"Error during import: {str(e)}"
                print(f"❌ {error_msg}")
                update_import_progress(job_id, 0, error_msg)
        
        thread = threading.Thread(target=import_thread)
        thread.daemon = True
        thread.start()
        
        return jsonify({
            "success": True,
            "message": "Import started successfully",
            "job_id": job_id
        })
        
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/import_google_sheets', methods=['POST'])
@login_required
def import_google_sheets():
    """Import data from Google Sheets"""
    try:
        db_name = request.form.get('db_name')
        table_name = request.form.get('table_name')
        sheets_url = request.form.get('sheets_url')
        column_mapping = request.form.get('column_mapping', '{}')
        
        if not all([db_name, table_name, sheets_url]):
            return jsonify({"error": "Database, table, and Google Sheets URL are required"})
        
        job_id = f"sheets_import_{int(time.time())}"
        update_import_progress(job_id, 0, "Starting Google Sheets import...")
        
        def import_thread():
            try:
                update_import_progress(job_id, 20, "Downloading data from Google Sheets...")
                df = import_from_google_sheets(sheets_url)
                df = df.replace({np.nan: None})
                df = df.dropna(how='all')
                total_rows = len(df)
                
                if total_rows == 0:
                    update_import_progress(job_id, 0, "No valid data rows found in Google Sheets")
                    return
                
                if column_mapping:
                    try:
                        mapping_dict = json.loads(column_mapping)
                        if mapping_dict:
                            df = df.rename(columns=mapping_dict)
                    except json.JSONDecodeError as e:
                        update_import_progress(job_id, 0, f"Error parsing column mapping: {str(e)}")
                        return
                
                # Exclude identity/auto-increment columns
                try:
                    columns_info = get_table_columns_with_types(db_name, table_name)
                    identity_columns = []
                    for col_info in columns_info:
                        if is_identity_column(db_name, table_name, col_info['name']):
                            identity_columns.append(col_info['name'])
                    for col in identity_columns:
                        if col in df.columns:
                            df = df.drop(columns=col)
                            print(f"Dropped identity column: {col}")
                except Exception as e:
                    print(f"Warning: Could not determine identity columns: {e}")
                
                update_import_progress(job_id, 40, "Connecting to database...")
                
                # Use SQLAlchemy for better compatibility
                engine = get_sqlalchemy_engine(db_name)
                if not engine:
                    update_import_progress(job_id, 0, f"Error: Could not connect to database {db_name}")
                    return
                
                update_import_progress(job_id, 60, f"Importing {total_rows} rows...")
                
                # Import data in chunks to handle large files
                chunk_size = 1000
                imported_rows = 0
                
                for i in range(0, len(df), chunk_size):
                    chunk = df[i:i + chunk_size]
                    chunk.to_sql(table_name, engine, if_exists='append', index=False, method='multi')
                    imported_rows += len(chunk)
                    
                    # Update progress
                    progress = 60 + (imported_rows / total_rows) * 35
                    update_import_progress(job_id, int(progress), f"Imported {imported_rows}/{total_rows} rows...")
                
                engine.dispose()
                update_import_progress(job_id, 100, f"Successfully imported {total_rows} rows from Google Sheets")
                
                log_activity(current_user.id, 'sheets_import', f"Database: {db_name}, Table: {table_name}, Rows: {total_rows}")
                
            except Exception as e:
                error_msg = f"Error during Google Sheets import: {str(e)}"
                print(f"❌ {error_msg}")
                update_import_progress(job_id, 0, error_msg)
        
        thread = threading.Thread(target=import_thread)
        thread.daemon = True
        thread.start()
        
        return jsonify({
            "success": True,
            "message": "Google Sheets import started successfully",
            "job_id": job_id
        })
        
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/import_progress/<job_id>')
@login_required
def get_import_progress(job_id):
    """Get import progress for a specific job"""
    progress_data = import_progress.get(job_id, {"progress": 0, "message": "Job not found"})
    return jsonify(progress_data)

@database_tool_bp.route('/api/get_csv_columns', methods=['POST'])
@login_required
def get_csv_columns():
    """Get column names from CSV file"""
    try:
        csv_file = request.files.get('csv_file')
        if not csv_file:
            return jsonify({"error": "No CSV file provided"})
        
        # Read the file content
        csv_content = csv_file.read()
        csv_file_obj = io.BytesIO(csv_content)
        
        df = pd.read_csv(csv_file_obj)
        columns = list(df.columns)
        return jsonify({"columns": columns})
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/add_database', methods=['POST'])
@login_required
def add_database():
    """Add a new database connection"""
    try:
        db_name = request.json.get('db_name')
        db_type = request.json.get('db_type', 'postgresql')
        host = request.json.get('host')
        port = request.json.get('port')
        database = request.json.get('database')
        user = request.json.get('user')
        password = request.json.get('password')
        
        if not all([db_name, host, port, database, user, password]):
            return jsonify({"error": "All fields are required"})
        
        # Convert port to integer
        try:
            port = int(port)
        except (ValueError, TypeError):
            return jsonify({"error": "Port must be a valid integer"})
        
        # Test connection
        try:
            if db_type == "postgresql":
                conn = psycopg2.connect(
                    host=host,
                    port=port,
                    database=database,
                    user=user,
                    password=password
                )
            elif db_type == "mysql":
                conn = pymysql.connect(
                    host=host,
                    port=port,
                    database=database,
                    user=user,
                    password=password
                )
            elif db_type == "sqlite":
                conn = sqlite3.connect(database)
            
            conn.close()
        except Exception as e:
            return jsonify({"error": f"Connection failed: {str(e)}"})
        
        # Add to configurations
        DB_CONFIGS[db_name] = {
            "type": db_type,
            "host": host,
            "port": port,  # Now stored as int
            "database": database,
            "user": user,
            "password": password
        }
        
        log_activity(current_user.id, 'database_added', f"Added database: {db_name}")
        
        return jsonify({
            "success": True,
            "message": f"Database '{db_name}' added successfully"
        })
        
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/delete_database/<db_name>', methods=['DELETE'])
@login_required
def delete_database(db_name):
    """Delete a database connection"""
    try:
        if db_name not in DB_CONFIGS:
            return jsonify({"error": f"Database '{db_name}' not found"})
        
        # Don't allow deleting the primary DB
        if db_name == "Primary DB":
            return jsonify({"error": "Cannot delete Primary DB"})
        
        del DB_CONFIGS[db_name]
        
        log_activity(current_user.id, 'database_deleted', f"Deleted database: {db_name}")
        
        return jsonify({
            "success": True,
            "message": f"Database '{db_name}' deleted successfully"
        })
        
    except Exception as e:
        return jsonify({"error": str(e)})

@database_tool_bp.route('/api/get_database_configs')
@login_required
def get_database_configs():
    """Get all database configurations"""
    return jsonify(DB_CONFIGS)

def init_database_tool(app):
    init_user_db()
    print("🧪 Testing default database connection...")
    if "Primary DB" in DB_CONFIGS:
        is_connected = check_db_connection("Primary DB")
        status = "✅ Connected" if is_connected else "❌ Failed"
        print(f"   Primary DB: {status}")
    
    app.register_blueprint(database_tool_bp, url_prefix='/tools/database_tool')



# import os
# import psycopg2
# import pandas as pd
# import io
# import time
# import threading
# import requests
# import json
# import re
# import sqlite3
# from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, session
# from urllib.parse import urlparse, quote
# from sqlalchemy import create_engine, text
# import numpy as np
# from datetime import datetime
# import pymysql
# from flask_login import login_required, current_user

# # Correct blueprint name and template folder
# database_tool_bp = Blueprint('database_tool', __name__, template_folder='templates')

# # Database configurations - will be loaded from JSON file
# DB_CONFIGS = {}
# DB_CONFIG_FILE = "database_configs.json"

# # Local SQLite3 for activity logs
# ACTIVITY_DB_PATH = "activity_logs.db"

# # Database configurations with multiple database types
# DB_CONFIGS = {
#     "Primary DB": {
#         "type": "postgresql",
#         "host": "43.243.79.40",
#         "port": 5432,
#         "database": "postgres",
#         "user": "postgres",
#         "password": "Sa@123"
#     }
# }

# # Local SQLite3 for user management
# USER_DB_PATH = "users.db"

# # Store import progress globally
# import_progress = {}

# @database_tool_bp.route('/')
# def database_index():
#     """Main database tool page - serves the combined template"""
#     if 'user_id' not in session:
#         return redirect(url_for('login_signup'))
    
#     db_names = list(DB_CONFIGS.keys())
#     return render_template('database_tool.html', db_names=db_names)

# @database_tool_bp.route('/sql-console')
# def sql_console_redirect():
#     """Redirect to main page with SQL console focus"""
#     return redirect(url_for('database_tool.database_index'))

# @database_tool_bp.route('/data-import')
# def data_import_redirect():
#     """Redirect to main page with data import focus"""
#     return redirect(url_for('database_tool.database_index'))

# # ... (rest of your existing functions remain the same)

# def init_user_db():
#     """Initialize SQLite database for user management"""
#     conn = sqlite3.connect(USER_DB_PATH)
#     cursor = conn.cursor()
    
#     # Users table
#     cursor.execute('''
#         CREATE TABLE IF NOT EXISTS users (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             username TEXT UNIQUE NOT NULL,
#             email TEXT UNIQUE NOT NULL,
#             password TEXT NOT NULL,
#             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
#         )
#     ''')
    
#     # Activity logs table
#     cursor.execute('''
#         CREATE TABLE IF NOT EXISTS activity_logs (
#             id INTEGER PRIMARY KEY AUTOINCREMENT,
#             user_id INTEGER,
#             action TEXT NOT NULL,
#             details TEXT,
#             timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
#             FOREIGN KEY (user_id) REFERENCES users (id)
#         )
#     ''')
    
#     # Create default admin user if not exists
#     cursor.execute("SELECT COUNT(*) FROM users WHERE username = 'admin'")
#     if cursor.fetchone()[0] == 0:
#         cursor.execute(
#             "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
#             ('admin', 'admin@example.com', 'admin123')
#         )
    
#     conn.commit()
#     conn.close()

# def get_sqlalchemy_engine(db_name):
#     """Create and return a SQLAlchemy engine for specific DB"""
#     if db_name not in DB_CONFIGS:
#         return None
    
#     config = DB_CONFIGS[db_name]
#     try:
#         if config["type"] == "postgresql":
#             encoded_password = quote(config['password'], safe='')
#             connection_string = f"postgresql://{config['user']}:{encoded_password}@{config['host']}:{config['port']}/{config['database']}"
#         elif config["type"] == "mysql":
#             connection_string = f"mysql+pymysql://{config['user']}:{config['password']}@{config['host']}:{config['port']}/{config['database']}"
#         elif config["type"] == "sqlite":
#             connection_string = f"sqlite:///{config['database']}"
#         else:
#             # Default to PostgreSQL
#             encoded_password = quote(config['password'], safe='')
#             connection_string = f"postgresql://{config['user']}:{encoded_password}@{config['host']}:{config['port']}/{config['database']}"
        
#         engine = create_engine(connection_string)
#         return engine
#     except Exception as e:
#         print(f"❌ Error creating SQLAlchemy engine for {db_name}: {e}")
#         return None

# def get_db_connection(db_name):
#     """Create and return a database connection for specific DB"""
#     if db_name not in DB_CONFIGS:
#         return None
    
#     config = DB_CONFIGS[db_name]
#     try:
#         if config["type"] == "postgresql":
#             conn = psycopg2.connect(
#                 host=config["host"],
#                 port=int(config["port"]),  # Convert to int
#                 database=config["database"],
#                 user=config["user"],
#                 password=config["password"]
#             )
#         elif config["type"] == "mysql":
#             conn = pymysql.connect(
#                 host=config["host"],
#                 port=int(config["port"]),  # Convert to int
#                 database=config["database"],
#                 user=config["user"],
#                 password=config["password"]
#             )
#         elif config["type"] == "sqlite":
#             conn = sqlite3.connect(config["database"])
#         else:
#             # Default to PostgreSQL
#             conn = psycopg2.connect(
#                 host=config["host"],
#                 port=int(config["port"]),  # Convert to int
#                 database=config["database"],
#                 user=config["user"],
#                 password=config["password"]
#             )
        
#         return conn
#     except Exception as e:
#         print(f"❌ Error connecting to database {db_name}: {e}")
#         return None

# def check_db_connection(db_name):
#     """Check if database connection is successful"""
#     conn = get_db_connection(db_name)
#     if conn:
#         conn.close()
#         return True
#     return False

# def get_all_tables(db_name):
#     """Get all table names from the specific database"""
#     conn = get_db_connection(db_name)
#     if not conn:
#         return []
    
#     try:
#         if DB_CONFIGS[db_name]["type"] == "postgresql":
#             cursor = conn.cursor()
#             cursor.execute("""
#                 SELECT table_name 
#                 FROM information_schema.tables 
#                 WHERE table_schema = 'public'
#                 ORDER BY table_name;
#             """)
#             tables = [row[0] for row in cursor.fetchall()]
#             cursor.close()
#         elif DB_CONFIGS[db_name]["type"] == "mysql":
#             cursor = conn.cursor()
#             cursor.execute("""
#                 SELECT table_name 
#                 FROM information_schema.tables 
#                 WHERE table_schema = DATABASE()
#                 ORDER BY table_name;
#             """)
#             tables = [row[0] for row in cursor.fetchall()]
#             cursor.close()
#         elif DB_CONFIGS[db_name]["type"] == "sqlite":
#             cursor = conn.cursor()
#             cursor.execute("""
#                 SELECT name 
#                 FROM sqlite_master 
#                 WHERE type='table'
#                 ORDER BY name;
#             """)
#             tables = [row[0] for row in cursor.fetchall()]
#             cursor.close()
#         else:
#             tables = []
        
#         conn.close()
#         return tables
#     except Exception as e:
#         print(f"❌ Error fetching tables from {db_name}: {e}")
#         if conn:
#             conn.close()
#         return []

# def get_table_columns_with_types(db_name, table_name):
#     """Get column names and types for a specific table"""
#     conn = get_db_connection(db_name)
#     if not conn:
#         return []
    
#     try:
#         if DB_CONFIGS[db_name]["type"] == "postgresql":
#             cursor = conn.cursor()
#             cursor.execute(f"""
#                 SELECT column_name, data_type 
#                 FROM information_schema.columns 
#                 WHERE table_name = '{table_name}' 
#                 ORDER BY ordinal_position;
#             """)
#             columns = [{"name": row[0], "type": row[1]} for row in cursor.fetchall()]
#             cursor.close()
#         elif DB_CONFIGS[db_name]["type"] == "mysql":
#             cursor = conn.cursor()
#             cursor.execute(f"""
#                 SELECT column_name, data_type 
#                 FROM information_schema.columns 
#                 WHERE table_name = '{table_name}' 
#                 AND table_schema = DATABASE()
#                 ORDER BY ordinal_position;
#             """)
#             columns = [{"name": row[0], "type": row[1]} for row in cursor.fetchall()]
#             cursor.close()
#         elif DB_CONFIGS[db_name]["type"] == "sqlite":
#             cursor = conn.cursor()
#             cursor.execute(f"PRAGMA table_info({table_name})")
#             columns = [{"name": row[1], "type": row[2]} for row in cursor.fetchall()]
#             cursor.close()
#         else:
#             columns = []
        
#         conn.close()
#         return columns
#     except Exception as e:
#         print(f"Error fetching columns for {table_name}: {e}")
#         if conn:
#             conn.close()
#         return []

# def is_identity_column(db_name, table_name, column_name):
#     """Check if a column is an identity/auto-increment column"""
#     if db_name not in DB_CONFIGS:
#         return False
    
#     config = DB_CONFIGS[db_name]
#     db_type = config["type"]
#     conn = get_db_connection(db_name)
#     if not conn:
#         return False
    
#     try:
#         cursor = conn.cursor()
#         is_identity = False
        
#         if db_type == "postgresql":
#             cursor.execute("""
#                 SELECT attidentity
#                 FROM pg_attribute a
#                 JOIN pg_class c ON a.attrelid = c.oid
#                 JOIN pg_namespace n ON c.relnamespace = n.oid
#                 WHERE c.relname = %s
#                 AND n.nspname = 'public'
#                 AND a.attname = %s
#                 AND NOT a.attisdropped
#             """, (table_name, column_name))
#             result = cursor.fetchone()
#             is_identity = result and result[0] in ('a', 'd')  # 'a' always, 'd' by default
        
#         elif db_type == "mysql":
#             cursor.execute(f"""
#                 SHOW COLUMNS FROM `{table_name}` LIKE '{column_name}'
#             """)
#             result = cursor.fetchone()
#             # SHOW COLUMNS: Field, Type, Null, Key, Default, Extra (index 5 is Extra)
#             is_identity = result and len(result) > 5 and result[5] == 'auto_increment'
        
#         elif db_type == "sqlite":
#             cursor.execute(f"PRAGMA table_info({table_name})")
#             for row in cursor.fetchall():
#                 if row[1] == column_name and row[5] == 1:  # pk == 1 (autoincrement primary key)
#                     is_identity = True
#                     break
        
#         cursor.close()
#         conn.close()
#         return is_identity
    
#     except Exception as e:
#         print(f"Error checking if {column_name} is identity in {table_name}: {e}")
#         if conn:
#             conn.close()
#         return False

# def execute_query(db_name, query):
#     """Execute a SQL query on specific database and return results"""
#     # Fix case sensitivity issues in the query
#     fixed_query = fix_table_names_in_query(db_name, query)
    
#     print(f"🔍 Original Query: {query}")  # Debug
#     print(f"🔍 Fixed Query: {fixed_query}")  # Debug
    
#     # For SELECT queries, use SQLAlchemy
#     if fixed_query.strip().upper().startswith('SELECT'):
#         engine = get_sqlalchemy_engine(db_name)
#         if not engine:
#             return {"error": f"Could not connect to database: {db_name}"}
        
#         try:
#             with engine.connect() as connection:
#                 df = pd.read_sql_query(text(fixed_query), connection)
            
#             return {
#                 "success": True,
#                 "data": df.replace({np.nan: None}).to_dict('records'),
#                 "columns": list(df.columns),
#                 "row_count": len(df)
#             }
#         except Exception as e:
#             return {"error": str(e)}
#     else:
#         # For non-SELECT queries, use direct connection
#         conn = get_db_connection(db_name)
#         if not conn:
#             return {"error": f"Could not connect to database: {db_name}"}
        
#         try:
#             cursor = conn.cursor()
#             cursor.execute(fixed_query)
#             conn.commit()
#             affected_rows = cursor.rowcount
#             cursor.close()
#             conn.close()
#             return {
#                 "success": True,
#                 "message": f"Query executed successfully. {affected_rows} row(s) affected."
#             }
#         except Exception as e:
#             if conn:
#                 conn.close()
#             return {"error": str(e)}

# def fix_table_names_in_query(db_name, query):
#     """Fix table names in query to handle database case sensitivity"""
#     if db_name not in DB_CONFIGS:
#         return query
    
#     config = DB_CONFIGS[db_name]
#     tables = get_all_tables(db_name)
#     fixed_query = query
    
#     for table_name in tables:
#         if config["type"] in ["mysql", "postgresql"]:
#             # For MySQL/MariaDB and PostgreSQL, quote table names if they contain special characters or are case-sensitive
#             if (table_name != table_name.lower() or 
#                 ' ' in table_name or 
#                 '-' in table_name or
#                 any(char in table_name for char in ['-', ' ', '.', ',', '(', ')', '/', '\\'])):
                
#                 if config["type"] == "mysql":
#                     # MySQL/MariaDB uses backticks
#                     pattern = r'\b' + re.escape(table_name) + r'\b'
#                     fixed_query = re.sub(pattern, f'`{table_name}`', fixed_query)
#                 elif config["type"] == "postgresql":
#                     # PostgreSQL uses double quotes
#                     pattern = r'\b' + re.escape(table_name) + r'\b'
#                     fixed_query = re.sub(pattern, f'"{table_name}"', fixed_query)
    
#     return fixed_query

# def fix_sql_syntax(query):
#     """Attempt to fix common SQL syntax errors"""
#     original_query = query.strip()
#     fixed_query = original_query
    
#     try:
#         # Add semicolon if missing
#         if not fixed_query.endswith(';'):
#             fixed_query += ';'
        
#         return fixed_query
#     except Exception as e:
#         return original_query

# def update_import_progress(job_id, progress, message=""):
#     """Update import progress for a specific job"""
#     import_progress[job_id] = {
#         "progress": progress,
#         "message": message,
#         "timestamp": time.time()
#     }

# def import_from_google_sheets(sheets_url):
#     """Import data from Google Sheets URL with better error handling"""
#     try:
#         # Clean the URL
#         if '/edit#' in sheets_url:
#             sheets_url = sheets_url.split('/edit#')[0] + '/edit'
#         if '/edit?' in sheets_url:
#             sheets_url = sheets_url.split('/edit?')[0] + '/edit'
        
#         # Extract sheet ID from URL
#         if '/spreadsheets/d/' in sheets_url:
#             sheet_id = sheets_url.split('/spreadsheets/d/')[1].split('/')[0]
#         else:
#             raise Exception("Invalid Google Sheets URL format")
        
#         # Construct export URL
#         csv_url = f'https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv'
        
#         # Add headers to avoid 403 errors
#         headers = {
#             'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
#         }
        
#         response = requests.get(csv_url, headers=headers, timeout=30)
#         response.raise_for_status()
        
#         # Check if we got a valid CSV
#         content = response.text.strip()
#         if not content or 'DOCTYPE html' in content or '<html' in content:
#             raise Exception("Could not access Google Sheets data. Make sure the sheet is publicly accessible.")
        
#         csv_data = io.StringIO(content)
#         df = pd.read_csv(csv_data)
        
#         if df.empty:
#             raise Exception("The Google Sheets document appears to be empty")
        
#         return df
#     except requests.exceptions.RequestException as e:
#         raise Exception(f"Failed to download from Google Sheets: {str(e)}")
#     except Exception as e:
#         raise Exception(f"Failed to import from Google Sheets: {str(e)}")

# def log_activity(user_id, action, details=""):
#     """Log user activity to SQLite database"""
#     conn = sqlite3.connect(USER_DB_PATH)
#     cursor = conn.cursor()
#     cursor.execute(
#         "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
#         (user_id, action, details)
#     )
#     conn.commit()
#     conn.close()

# # API Routes
# @database_tool_bp.route('/api/get_tables/<db_name>')
# def get_tables(db_name):
#     """Get tables for a specific database"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     if not check_db_connection(db_name):
#         return jsonify({"error": f"Could not connect to database: {db_name}", "tables": []})
    
#     tables = get_all_tables(db_name)
#     return jsonify({"tables": tables})

# @database_tool_bp.route('/api/get_table_columns/<db_name>/<table_name>')
# def get_table_columns(db_name, table_name):
#     """Get column names for a specific table"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     columns = get_table_columns_with_types(db_name, table_name)
#     return jsonify({"columns": columns})

# @database_tool_bp.route('/api/test_connection/<db_name>')
# def test_connection(db_name):
#     """Test database connection"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     is_connected = check_db_connection(db_name)
#     tables = get_all_tables(db_name) if is_connected else []
    
#     return jsonify({
#         "connected": is_connected,
#         "tables": tables,
#         "table_count": len(tables)
#     })

# @database_tool_bp.route('/api/execute_query', methods=['POST'])
# def execute_sql_query():
#     """Execute SQL query from the console"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     db_name = request.json.get('db_name', '')
#     query = request.json.get('query', '')
    
#     if not db_name or not query:
#         return jsonify({"error": "Database and query are required"})
    
#     start_time = time.time()
#     result = execute_query(db_name, query)
#     execution_time = round(time.time() - start_time, 3)
    
#     # Log the query execution
#     log_activity(session['user_id'], 'query_execution', 
#                 f"Database: {db_name}, Query: {query[:100]}..., Time: {execution_time}s")
    
#     if "data" in result:
#         result["execution_time"] = execution_time
    
#     return jsonify(result)

# @database_tool_bp.route('/api/fix_sql', methods=['POST'])
# def fix_sql():
#     """Fix SQL syntax errors"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     query = request.json.get('query', '')
#     if not query:
#         return jsonify({"error": "No query provided"})
    
#     try:
#         fixed_query = fix_sql_syntax(query)
#         return jsonify({
#             "success": True,
#             "original": query,
#             "fixed": fixed_query,
#             "changed": fixed_query != query
#         })
#     except Exception as e:
#         return jsonify({"error": f"Failed to fix SQL: {str(e)}"})

# @database_tool_bp.route('/api/download_excel', methods=['POST'])
# def download_excel():
#     """Download query results as Excel file"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     try:
#         db_name = request.json.get('db_name', '')
#         query = request.json.get('query', '')
        
#         if not db_name or not query:
#             return jsonify({"error": "Database and query are required"})
        
#         result = execute_query(db_name, query)
#         if "error" in result:
#             return jsonify(result)
        
#         # Create Excel file
#         output = io.BytesIO()
#         df = pd.DataFrame(result["data"])
        
#         with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
#             df.to_excel(writer, sheet_name='Query Results', index=False)
        
#         output.seek(0)
        
#         log_activity(session['user_id'], 'download_excel', f"Database: {db_name}")
        
#         return send_file(
#             output,
#             as_attachment=True,
#             download_name='query_results.xlsx',
#             mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
#         )
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/import_csv', methods=['POST'])
# def import_csv():
#     """Import CSV data into a table"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     try:
#         db_name = request.form.get('db_name')
#         table_name = request.form.get('table_name')
#         csv_file = request.files.get('csv_file')
#         column_mapping = request.form.get('column_mapping', '{}')
        
#         if not all([db_name, table_name, csv_file]):
#             return jsonify({"error": "Database, table, and CSV file are required"})
        
#         # Read the file content immediately before the thread starts
#         csv_content = csv_file.read()
#         csv_filename = csv_file.filename
        
#         job_id = f"import_{int(time.time())}"
#         update_import_progress(job_id, 0, "Starting import process...")
        
#         def import_thread():
#             try:
#                 update_import_progress(job_id, 10, "Reading CSV file...")
                
#                 # Create a file-like object from the stored content
#                 csv_file_obj = io.BytesIO(csv_content)
                
#                 # Read CSV from the file-like object
#                 df = pd.read_csv(csv_file_obj)
#                 df = df.replace({np.nan: None})
#                 df = df.dropna(how='all')
#                 total_rows = len(df)
                
#                 if total_rows == 0:
#                     update_import_progress(job_id, 0, "No valid data rows found in CSV")
#                     return
                
#                 if column_mapping:
#                     try:
#                         mapping_dict = json.loads(column_mapping)
#                         if mapping_dict:
#                             df = df.rename(columns=mapping_dict)
#                     except json.JSONDecodeError as e:
#                         update_import_progress(job_id, 0, f"Error parsing column mapping: {str(e)}")
#                         return
                
#                 # Exclude identity/auto-increment columns
#                 try:
#                     columns_info = get_table_columns_with_types(db_name, table_name)
#                     identity_columns = []
#                     for col_info in columns_info:
#                         if is_identity_column(db_name, table_name, col_info['name']):
#                             identity_columns.append(col_info['name'])
#                     for col in identity_columns:
#                         if col in df.columns:
#                             df = df.drop(columns=col)
#                             print(f"Dropped identity column: {col}")
#                 except Exception as e:
#                     print(f"Warning: Could not determine identity columns: {e}")
                
#                 update_import_progress(job_id, 30, "Connecting to database...")
                
#                 # Use SQLAlchemy for better compatibility
#                 engine = get_sqlalchemy_engine(db_name)
#                 if not engine:
#                     update_import_progress(job_id, 0, f"Error: Could not connect to database {db_name}")
#                     return
                
#                 update_import_progress(job_id, 50, f"Importing {total_rows} rows...")
                
#                 # Import data in chunks to handle large files
#                 chunk_size = 1000
#                 imported_rows = 0
                
#                 for i in range(0, len(df), chunk_size):
#                     chunk = df[i:i + chunk_size]
#                     chunk.to_sql(table_name, engine, if_exists='append', index=False, method='multi')
#                     imported_rows += len(chunk)
                    
#                     # Update progress
#                     progress = 50 + (imported_rows / total_rows) * 45
#                     update_import_progress(job_id, int(progress), f"Imported {imported_rows}/{total_rows} rows...")
                
#                 engine.dispose()
#                 update_import_progress(job_id, 100, f"Successfully imported {total_rows} rows into {table_name}")
                
#                 log_activity(session['user_id'], 'csv_import', f"Database: {db_name}, Table: {table_name}, Rows: {total_rows}")
                
#             except Exception as e:
#                 error_msg = f"Error during import: {str(e)}"
#                 print(f"❌ {error_msg}")
#                 update_import_progress(job_id, 0, error_msg)
        
#         thread = threading.Thread(target=import_thread)
#         thread.daemon = True
#         thread.start()
        
#         return jsonify({
#             "success": True,
#             "message": "Import started successfully",
#             "job_id": job_id
#         })
        
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/import_google_sheets', methods=['POST'])
# def import_google_sheets():
#     """Import data from Google Sheets"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     try:
#         db_name = request.form.get('db_name')
#         table_name = request.form.get('table_name')
#         sheets_url = request.form.get('sheets_url')
#         column_mapping = request.form.get('column_mapping', '{}')
        
#         if not all([db_name, table_name, sheets_url]):
#             return jsonify({"error": "Database, table, and Google Sheets URL are required"})
        
#         job_id = f"sheets_import_{int(time.time())}"
#         update_import_progress(job_id, 0, "Starting Google Sheets import...")
        
#         def import_thread():
#             try:
#                 update_import_progress(job_id, 20, "Downloading data from Google Sheets...")
#                 df = import_from_google_sheets(sheets_url)
#                 df = df.replace({np.nan: None})
#                 df = df.dropna(how='all')
#                 total_rows = len(df)
                
#                 if total_rows == 0:
#                     update_import_progress(job_id, 0, "No valid data rows found in Google Sheets")
#                     return
                
#                 if column_mapping:
#                     try:
#                         mapping_dict = json.loads(column_mapping)
#                         if mapping_dict:
#                             df = df.rename(columns=mapping_dict)
#                     except json.JSONDecodeError as e:
#                         update_import_progress(job_id, 0, f"Error parsing column mapping: {str(e)}")
#                         return
                
#                 # Exclude identity/auto-increment columns
#                 try:
#                     columns_info = get_table_columns_with_types(db_name, table_name)
#                     identity_columns = []
#                     for col_info in columns_info:
#                         if is_identity_column(db_name, table_name, col_info['name']):
#                             identity_columns.append(col_info['name'])
#                     for col in identity_columns:
#                         if col in df.columns:
#                             df = df.drop(columns=col)
#                             print(f"Dropped identity column: {col}")
#                 except Exception as e:
#                     print(f"Warning: Could not determine identity columns: {e}")
                
#                 update_import_progress(job_id, 40, "Connecting to database...")
                
#                 # Use SQLAlchemy for better compatibility
#                 engine = get_sqlalchemy_engine(db_name)
#                 if not engine:
#                     update_import_progress(job_id, 0, f"Error: Could not connect to database {db_name}")
#                     return
                
#                 update_import_progress(job_id, 60, f"Importing {total_rows} rows...")
                
#                 # Import data in chunks to handle large files
#                 chunk_size = 1000
#                 imported_rows = 0
                
#                 for i in range(0, len(df), chunk_size):
#                     chunk = df[i:i + chunk_size]
#                     chunk.to_sql(table_name, engine, if_exists='append', index=False, method='multi')
#                     imported_rows += len(chunk)
                    
#                     # Update progress
#                     progress = 60 + (imported_rows / total_rows) * 35
#                     update_import_progress(job_id, int(progress), f"Imported {imported_rows}/{total_rows} rows...")
                
#                 engine.dispose()
#                 update_import_progress(job_id, 100, f"Successfully imported {total_rows} rows from Google Sheets")
                
#                 log_activity(session['user_id'], 'sheets_import', f"Database: {db_name}, Table: {table_name}, Rows: {total_rows}")
                
#             except Exception as e:
#                 error_msg = f"Error during Google Sheets import: {str(e)}"
#                 print(f"❌ {error_msg}")
#                 update_import_progress(job_id, 0, error_msg)
        
#         thread = threading.Thread(target=import_thread)
#         thread.daemon = True
#         thread.start()
        
#         return jsonify({
#             "success": True,
#             "message": "Google Sheets import started successfully",
#             "job_id": job_id
#         })
        
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/import_progress/<job_id>')
# def get_import_progress(job_id):
#     """Get import progress for a specific job"""
#     progress_data = import_progress.get(job_id, {"progress": 0, "message": "Job not found"})
#     return jsonify(progress_data)

# @database_tool_bp.route('/api/get_csv_columns', methods=['POST'])
# def get_csv_columns():
#     """Get column names from CSV file"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     try:
#         csv_file = request.files.get('csv_file')
#         if not csv_file:
#             return jsonify({"error": "No CSV file provided"})
        
#         # Read the file content
#         csv_content = csv_file.read()
#         csv_file_obj = io.BytesIO(csv_content)
        
#         df = pd.read_csv(csv_file_obj)
#         columns = list(df.columns)
#         return jsonify({"columns": columns})
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/add_database', methods=['POST'])
# def add_database():
#     """Add a new database connection"""
#     if 'user_id' not in session:
#         return jsonify({"error": "Authentication required"})
    
#     try:
#         db_name = request.json.get('db_name')
#         db_type = request.json.get('db_type', 'postgresql')
#         host = request.json.get('host')
#         port = request.json.get('port')
#         database = request.json.get('database')
#         user = request.json.get('user')
#         password = request.json.get('password')
        
#         if not all([db_name, host, port, database, user, password]):
#             return jsonify({"error": "All fields are required"})
        
#         # Convert port to integer
#         try:
#             port = int(port)
#         except (ValueError, TypeError):
#             return jsonify({"error": "Port must be a valid integer"})
        
#         # Test connection
#         try:
#             if db_type == "postgresql":
#                 conn = psycopg2.connect(
#                     host=host,
#                     port=port,
#                     database=database,
#                     user=user,
#                     password=password
#                 )
#             elif db_type == "mysql":
#                 conn = pymysql.connect(
#                     host=host,
#                     port=port,
#                     database=database,
#                     user=user,
#                     password=password
#                 )
#             elif db_type == "sqlite":
#                 conn = sqlite3.connect(database)
            
#             conn.close()
#         except Exception as e:
#             return jsonify({"error": f"Connection failed: {str(e)}"})
        
#         # Add to configurations
#         DB_CONFIGS[db_name] = {
#             "type": db_type,
#             "host": host,
#             "port": port,  # Now stored as int
#             "database": database,
#             "user": user,
#             "password": password
#         }
        
#         log_activity(session['user_id'], 'database_added', f"Added database: {db_name}")
        
#         return jsonify({
#             "success": True,
#             "message": f"Database '{db_name}' added successfully"
#         })
        
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/delete_database/<db_name>', methods=['DELETE'])
# @login_required
# def delete_database(db_name):
#     """Delete a database connection"""
#     try:
#         if db_name not in DB_CONFIGS:
#             return jsonify({"error": f"Database '{db_name}' not found"})
        
#         # Don't allow deleting the primary DB
#         if db_name == "Primary DB":
#             return jsonify({"error": "Cannot delete Primary DB"})
        
#         del DB_CONFIGS[db_name]
        
#         log_activity(current_user.id, 'database_deleted', f"Deleted database: {db_name}")
        
#         return jsonify({
#             "success": True,
#             "message": f"Database '{db_name}' deleted successfully"
#         })
        
#     except Exception as e:
#         return jsonify({"error": str(e)})

# @database_tool_bp.route('/api/get_database_configs')
# @login_required
# def get_database_configs():
#     """Get all database configurations"""
#     return jsonify(DB_CONFIGS)

# def init_database_tool(app):
#     print("🧪 Testing default database connection...")
#     if "Primary DB" in DB_CONFIGS:
#         is_connected = check_db_connection("Primary DB")
#         status = "✅ Connected" if is_connected else "❌ Failed"
#         print(f"   Primary DB: {status}")
    
#     app.register_blueprint(database_tool_bp, url_prefix='/tools/database_tool')