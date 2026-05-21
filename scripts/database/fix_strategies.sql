INSERT INTO strategies (uuid, name, description, status, strategy_type, account_id, is_enabled, total_pnl, total_return_pct, win_rate, total_trades, winning_trades, losing_trades)
VALUES 
    ('00000000-0000-0000-0000-000000000200', 'Trader_MA_Cross', '트레이더 이동평균 전략', 'ACTIVE', 'MOMENTUM', 2, true, 450000.00, 3.00, 0.60, 15, 9, 6),
    ('00000000-0000-0000-0000-000000000201', 'Trader_RSI', '트레이더 RSI 전략', 'ACTIVE', 'MEAN_REVERSION', 2, true, 280000.00, 1.87, 0.55, 11, 6, 5)
ON CONFLICT (name) DO NOTHING;
SELECT id, name, account_id, status FROM strategies ORDER BY id;
