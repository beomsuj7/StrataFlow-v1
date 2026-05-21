"""
KIS Open Trading API Module
Comprehensive Korea Investment & Securities API integration

This module provides access to all KIS Open Trading APIs including:
- Domestic Stock APIs (131 functions)
- Overseas Stock APIs (46 functions)
- Domestic Bond APIs (15 functions)
- Domestic Future/Option APIs (23 functions)
- Overseas Future/Option APIs (31 functions)
- ELW APIs (21 functions)
- ETF/ETN APIs (5 functions)

Total: 272+ API functions with both REST and WebSocket support
"""

# Import authentication functions
from .kis_auth import (
    auth,
    auth_ws,
    getTREnv,
    isPaperTrading,
    KISWebSocket,
)

# Import all API function modules
from . import domestic_stock_functions
from . import overseas_stock_functions
from . import domestic_bond_functions
from . import domestic_futureoption_functions
from . import overseas_futureoption_functions
from . import elw_functions
from . import etfetn_functions

# Import WebSocket modules
from . import domestic_stock_functions_ws
from . import overseas_stock_functions_ws
from . import domestic_bond_functions_ws
from . import domestic_futureoption_functions_ws
from . import overseas_futureoption_functions_ws
from . import elw_functions_ws
from . import etfetn_functions_ws

__all__ = [
    # Core auth functions
    'auth',
    'auth_ws',
    'getTREnv',
    'isPaperTrading',
    'KISWebSocket',
    
    # API modules
    'domestic_stock_functions',
    'overseas_stock_functions',
    'domestic_bond_functions',
    'domestic_futureoption_functions',
    'overseas_futureoption_functions',
    'elw_functions',
    'etfetn_functions',
    
    # WebSocket modules
    'domestic_stock_functions_ws',
    'overseas_stock_functions_ws',
    'domestic_bond_functions_ws',
    'domestic_futureoption_functions_ws',
    'overseas_futureoption_functions_ws',
    'elw_functions_ws',
    'etfetn_functions_ws',
]
