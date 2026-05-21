-- CRIT-01: Fix trader scopes (was ["read"], should be ["read","trade"])
UPDATE users SET scopes = '["read","trade"]' WHERE username = 'trader';

-- CRIT-03: Fix admin scopes naming consistency
-- Was ["admin","trader","viewer"], should be ["read","trade","admin"]
UPDATE users SET scopes = '["read","trade","admin"]' WHERE username = 'admin';

-- CRIT-02: Create account for trader user (user_id=2)
INSERT INTO accounts (uuid, user_id, account_number, account_name, initial_balance, cash_balance, available_cash, is_real_account)
VALUES ('00000000-0000-0000-0000-000000000020', 2, 'TRADER-PAPER-01', 'Trader 모의투자 계좌', 50000000.00, 38500000.00, 38500000.00, false)
ON CONFLICT (account_number) DO NOTHING;

-- Add positions for trader's account
INSERT INTO positions (uuid, account_id, symbol, quantity, average_price, current_price, strategy_name, opened_at)
SELECT vals.uuid, a.id, vals.symbol, vals.qty, vals.avg_price, vals.cur_price, vals.strategy, vals.opened
FROM accounts a,
(VALUES
  ('30000000-0000-0000-0000-000000000011'::varchar, '005930'::varchar, 80::int, 70000.00::decimal, 72400.00::decimal, 'MA_Crossover'::varchar, NOW() - INTERVAL '12 days'),
  ('30000000-0000-0000-0000-000000000012', '000660', 20, 172000.00, 178500.00, 'RSI_Oversold', NOW() - INTERVAL '8 days'),
  ('30000000-0000-0000-0000-000000000013', '035720', 40, 55000.00, 57310.00, 'MA_Crossover', NOW() - INTERVAL '4 days')
) AS vals(uuid, symbol, qty, avg_price, cur_price, strategy, opened)
WHERE a.account_number = 'TRADER-PAPER-01'
ON CONFLICT (uuid) DO NOTHING;

-- Add orders for trader's account
INSERT INTO orders (uuid, account_id, symbol, order_type, order_side, quantity, filled_quantity, price, average_fill_price, status, created_at, filled_at)
SELECT vals.uuid, a.id, vals.symbol, vals.otype, vals.side, vals.qty, vals.filled, vals.price, vals.fill_price, vals.status, vals.created, vals.filled_at
FROM accounts a,
(VALUES
  ('40000000-0000-0000-0000-000000000020'::varchar, '005930'::varchar, 'LIMIT'::varchar, 'BUY'::varchar, 80::int, 80::int, 70000.00::decimal, 70000.00::decimal, 'FILLED'::varchar, NOW() - INTERVAL '12 days', NOW() - INTERVAL '12 days'),
  ('40000000-0000-0000-0000-000000000021', '000660', 'LIMIT', 'BUY', 20, 20, 172000.00, 172000.00, 'FILLED', NOW() - INTERVAL '8 days', NOW() - INTERVAL '8 days'),
  ('40000000-0000-0000-0000-000000000022', '035720', 'MARKET', 'BUY', 40, 40, NULL, 55000.00, 'FILLED', NOW() - INTERVAL '4 days', NOW() - INTERVAL '4 days')
) AS vals(uuid, symbol, otype, side, qty, filled, price, fill_price, status, created, filled_at)
WHERE a.account_number = 'TRADER-PAPER-01'
ON CONFLICT (uuid) DO NOTHING;

-- Verify
SELECT 'USERS:' as info;
SELECT id, username, scopes FROM users ORDER BY id;
SELECT 'ACCOUNTS:' as info;
SELECT id, user_id, account_number, cash_balance FROM accounts ORDER BY id;
SELECT 'POSITIONS (trader):' as info;
SELECT p.uuid, p.account_id, p.symbol, p.quantity, p.average_price FROM positions p JOIN accounts a ON p.account_id = a.id WHERE a.user_id = 2;
