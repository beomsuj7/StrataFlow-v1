#!/bin/sh
# Backend entrypoint: run Alembic migrations then start uvicorn
# Handles the case where tables were created by schema.sql but
# alembic_version was never set.
set -e

echo "=== Running Alembic migrations ==="

# Check if alembic_version table exists
HAS_ALEMBIC=$(python -c "
import sys, os, sqlalchemy
url = os.environ.get('DATABASE_URL', '') or (
    'postgresql://{user}:{pw}@{host}:{port}/{db}'.format(
        user=os.environ.get('DB_USER','trading_user'),
        pw=os.environ.get('DB_PASSWORD',''),
        host=os.environ.get('DB_HOST','localhost'),
        port=os.environ.get('DB_PORT','5432'),
        db=os.environ.get('DB_NAME','trading_db'),
    )
)
engine = sqlalchemy.create_engine(url)
try:
    with engine.connect() as conn:
        has_alembic = sqlalchemy.inspect(engine).has_table('alembic_version')
        has_users = sqlalchemy.inspect(engine).has_table('users')
        if has_users and not has_alembic:
            print('STAMP')
        elif has_alembic:
            row = conn.execute(sqlalchemy.text('SELECT version_num FROM alembic_version')).first()
            if row:
                print('MIGRATE')
            else:
                # alembic_version exists but is empty -- tables may exist from schema.sql
                if has_users:
                    print('STAMP')
                else:
                    print('FRESH')
        else:
            print('FRESH')
finally:
    engine.dispose()
" 2>/dev/null || echo "FRESH")

case "$HAS_ALEMBIC" in
  STAMP)
    echo "[WARN] Tables exist but alembic_version is missing/empty"
    echo "[INFO] Detecting actual schema state and stamping base revision..."
    # Stamp to the initial migration (tables already exist from schema.sql),
    # then run upgrade to apply any subsequent migrations that add new
    # tables/columns not present in schema.sql.
    if ! alembic stamp 0001 2>&1; then
      echo "[ERROR] Alembic stamp 0001 FAILED -- aborting startup"
      exit 1
    fi
    echo "[INFO] Stamped 0001 -- applying remaining migrations..."
    if ! alembic upgrade head 2>&1; then
      echo "[ERROR] Alembic upgrade FAILED -- aborting startup"
      exit 1
    fi
    echo "[OK] Alembic stamp + upgrade OK"
    ;;
  MIGRATE)
    echo "[INFO] Applying pending migrations..."
    if ! alembic upgrade head 2>&1; then
      echo "[ERROR] Alembic upgrade FAILED -- aborting startup"
      exit 1
    fi
    echo "[OK] Alembic upgrade OK"
    ;;
  FRESH)
    echo "[INFO] Fresh database -- running all migrations..."
    if ! alembic upgrade head 2>&1; then
      echo "[ERROR] Alembic upgrade FAILED -- aborting startup"
      exit 1
    fi
    echo "[OK] Alembic upgrade OK"
    ;;
  *)
    echo "[INFO] Running migrations (default)..."
    if ! alembic upgrade head 2>&1; then
      echo "[ERROR] Alembic upgrade FAILED -- aborting startup"
      exit 1
    fi
    echo "[OK] Alembic upgrade OK"
    ;;
esac

echo "=== Seeding default users ==="

# Safety net: ensure critical columns exist (handles stale DB volumes)
python << 'SAFETY_NET_EOF'
import os, sys, traceback, sqlalchemy

url = os.environ.get('DATABASE_URL', '') or (
    'postgresql://{user}:{pw}@{host}:{port}/{db}'.format(
        user=os.environ.get('DB_USER','trading_user'),
        pw=os.environ.get('DB_PASSWORD',''),
        host=os.environ.get('DB_HOST','localhost'),
        port=os.environ.get('DB_PORT','5432'),
        db=os.environ.get('DB_NAME','trading_db'),
    )
)
try:
    engine = sqlalchemy.create_engine(url)
    PATCHES = [
        ('symbol_mappings', 'dart_corp_code', 'ALTER TABLE symbol_mappings ADD COLUMN IF NOT EXISTS dart_corp_code VARCHAR(8)'),
        ('news_articles',   'symbol',         'ALTER TABLE news_articles ADD COLUMN IF NOT EXISTS symbol VARCHAR(20)'),
        ('stocks',          'average_volume',  'ALTER TABLE stocks ADD COLUMN IF NOT EXISTS average_volume BIGINT'),
    ]
    with engine.begin() as conn:
        for table, col, ddl in PATCHES:
            has = conn.execute(sqlalchemy.text(
                "SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = :c"
            ), {'t': table, 'c': col}).first()
            if not has:
                try:
                    conn.execute(sqlalchemy.text(ddl))
                    print(f'  PATCHED: {table}.{col}')
                except Exception as patch_err:
                    print(f'  [WARN] Could not patch {table}.{col}: {patch_err}')
            else:
                print(f'  OK: {table}.{col} exists')
    engine.dispose()
except Exception as e:
    print(f'  [WARN] Column safety-net failed: {e}')
    traceback.print_exc()
SAFETY_NET_EOF

python << 'SEED_USERS_EOF'
import os, sys, json, uuid as _uuid, traceback
import sqlalchemy

url = os.environ.get('DATABASE_URL', '') or (
    'postgresql://{user}:{pw}@{host}:{port}/{db}'.format(
        user=os.environ.get('DB_USER','trading_user'),
        pw=os.environ.get('DB_PASSWORD',''),
        host=os.environ.get('DB_HOST','localhost'),
        port=os.environ.get('DB_PORT','5432'),
        db=os.environ.get('DB_NAME','trading_db'),
    )
)
engine = sqlalchemy.create_engine(url)

# Default users: (username, email, password, scopes_json)
USERS = [
    ('admin',  'admin@test.com',  os.environ.get('ADMIN_PASSWORD', 'admin123'),  json.dumps(['read','trade','admin'])),
    ('trader', 'trader@test.com', os.environ.get('TRADER_PASSWORD', 'trader123'), json.dumps(['read','trade'])),
    ('viewer', 'viewer@test.com', os.environ.get('VIEWER_PASSWORD', 'viewer123'), json.dumps(['read'])),
]

try:
    # Fix passlib 1.7.4 compatibility with bcrypt 4.x
    import bcrypt as _bcrypt_mod
    if not hasattr(_bcrypt_mod, '__about__'):
        _bcrypt_mod.__about__ = type('about', (), {'__version__': _bcrypt_mod.__version__})()
    from passlib.context import CryptContext
    pwd_ctx = CryptContext(schemes=['bcrypt'], deprecated='auto')
    hash_pw = pwd_ctx.hash
    print('  Using bcrypt password hashing')
except ImportError as e:
    print(f'  [WARN] passlib/bcrypt not available ({e}), using SHA-256 fallback')
    print(f'  [WARN] Login may fail if backend uses bcrypt!')
    import hashlib
    def hash_pw(pw):
        return hashlib.sha256(pw.encode()).hexdigest()

try:
    with engine.begin() as conn:
        for username, email, password, scopes in USERS:
            exists = conn.execute(
                sqlalchemy.text('SELECT 1 FROM users WHERE username = :u'),
                {'u': username}
            ).scalar()
            if exists:
                # Always update password hash to ensure it matches current hashing
                hashed = hash_pw(password)
                conn.execute(
                    sqlalchemy.text('UPDATE users SET hashed_password = :h, is_active = true, is_verified = true WHERE username = :u'),
                    {'h': hashed, 'u': username}
                )
                print(f'  UPDATE {username}: password hash refreshed')
                continue
            hashed = hash_pw(password)
            conn.execute(
                sqlalchemy.text(
                    'INSERT INTO users (uuid, username, email, hashed_password, scopes, is_active, is_verified) '
                    'VALUES (:uuid, :u, :e, :h, :s, true, true)'
                ),
                {'uuid': str(_uuid.uuid4()), 'u': username, 'e': email, 'h': hashed, 's': scopes}
            )
            print(f'  OK {username}: registered with scopes {scopes}')
except Exception as e:
    print(f'  [ERROR] User seeding failed: {e}')
    traceback.print_exc()
finally:
    engine.dispose()
SEED_USERS_EOF

echo "=== Seeding stock master data ==="
python -c "
import os, sys, uuid as _uuid
import sqlalchemy

url = os.environ.get('DATABASE_URL', '') or (
    'postgresql://{user}:{pw}@{host}:{port}/{db}'.format(
        user=os.environ.get('DB_USER','trading_user'),
        pw=os.environ.get('DB_PASSWORD',''),
        host=os.environ.get('DB_HOST','localhost'),
        port=os.environ.get('DB_PORT','5432'),
        db=os.environ.get('DB_NAME','trading_db'),
    )
)
engine = sqlalchemy.create_engine(url)

with engine.connect() as conn:
    count = conn.execute(sqlalchemy.text('SELECT count(*) FROM stocks')).scalar()
    if count and count > 0:
        print(f'  SKIP: stocks table already has {count} rows')
        # Still fix any remaining ISIN prefixes in existing data
        with engine.begin() as fix_conn:
            result = fix_conn.execute(sqlalchemy.text(
                \"\"\"UPDATE stocks SET name = REGEXP_REPLACE(name, '^[A-Z]{2}[0-9A-Z]{10}', '')
                   WHERE market = 'KOSDAQ'
                   AND name ~ '^[A-Z]{2}[0-9A-Z]{10}'\"\"\"
            ))
            if result.rowcount > 0:
                print(f'  FIX: Stripped ISIN prefix from {result.rowcount} KOSDAQ stock names')
        engine.dispose()
        sys.exit(0)

print('  Downloading KRX master data...')
from shared.database.stock_master_utils import get_stock_master
from pathlib import Path
import tempfile

tmpdir = Path(tempfile.mkdtemp())
inserted = 0

for market_name in ['kospi', 'kosdaq']:
    try:
        df = get_stock_master(market_name, base_dir=tmpdir)
        print(f'  {market_name.upper()}: {len(df)} records downloaded')
    except Exception as e:
        print(f'  [WARN] Failed to download {market_name}: {e}')
        continue

    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row['단축코드']).strip()
            name = str(row['한글명']).strip()
            if not symbol or not name:
                continue

            # Determine tradability
            is_tradable = True
            if market_name == 'kospi':
                mgmt = str(row.get('관리종목', ''))
                settle = str(row.get('정리매매', ''))
                if mgmt == '1' or settle == '1':
                    is_tradable = False
            else:
                mgmt = str(row.get('관리종목여부', ''))
                settle = str(row.get('정리매매여부', ''))
                if mgmt == '1' or settle == '1':
                    is_tradable = False

            # Market cap
            market_cap = None
            cap_col = '시가총액' if '시가총액' in row.index else None
            if cap_col:
                try:
                    market_cap = int(row[cap_col])
                except (ValueError, TypeError):
                    pass

            # Shares outstanding
            shares = None
            shares_col = '상장주수' if '상장주수' in row.index else None
            if shares_col:
                try:
                    shares = int(row[shares_col])
                except (ValueError, TypeError):
                    pass

            try:
                conn.execute(
                    sqlalchemy.text(
                        'INSERT INTO stocks (uuid, symbol, name, stock_type, market, currency, '
                        'is_tradable, market_status, lot_size, tick_size, market_cap, shares_outstanding) '
                        'VALUES (:uuid, :sym, :name, :stype, :mkt, :cur, :trd, :ms, :lot, :tick, :mcap, :shares) '
                        'ON CONFLICT (symbol) DO NOTHING'
                    ),
                    {
                        'uuid': str(_uuid.uuid4()),
                        'sym': symbol,
                        'name': name,
                        'stype': 'COMMON',
                        'mkt': market_name.upper(),
                        'cur': 'KRW',
                        'trd': is_tradable,
                        'ms': 'CLOSED',
                        'lot': 1,
                        'tick': 1,
                        'mcap': market_cap,
                        'shares': shares,
                    }
                )
                inserted += 1
            except Exception as e:
                pass  # skip duplicates or errors silently

print(f'  OK: Inserted {inserted} stocks')

# Fix KOSDAQ stock names with KR/HK ISIN prefix (12 chars like KR7000250001)
with engine.begin() as conn:
    result = conn.execute(sqlalchemy.text(
        \"\"\"UPDATE stocks SET name = REGEXP_REPLACE(name, '^[A-Z]{2}[0-9A-Z]{10}', '')
           WHERE market = 'KOSDAQ'
           AND name ~ '^[A-Z]{2}[0-9A-Z]{10}'\"\"\"
    ))
    if result.rowcount > 0:
        print(f'  FIX: Stripped ISIN prefix from {result.rowcount} KOSDAQ stock names')

engine.dispose()
" 2>&1 || echo "[WARN] Stock seeding failed (non-fatal)"

echo "=== Starting backend ==="
# Single worker: KIS WebSocket allows only 1 connection per appkey.
# Multiple workers would each start a bridge, causing "ALREADY IN USE appkey".
# Async FastAPI handles concurrency within a single process efficiently.
exec uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
