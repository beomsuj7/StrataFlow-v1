/**
 * Auth API Client - Authentication and Authorization
 * 
 * Handles JWT token-based authentication including:
 * - Login/Logout
 * - Token refresh
 * - User profile management
 * - Token storage with HttpOnly cookie support (fallback: localStorage)
 *
 * NOTE: Backend now sets HttpOnly cookies on /login.
 * localStorage is retained as a secondary mechanism for backward compatibility.
 * The browser will automatically send cookies; the client also attaches
 * the Authorization header from localStorage if available.
 */

import type {
  LoginRequest,
  TokenResponse,
  UserResponse,
  RefreshTokenRequest,
} from '@/types/api-types';

import { API_BASE_URL } from '@/lib/api/config';

// =====================================
// Token Storage (LocalStorage)
// =====================================

const TOKEN_KEY = 'access_token';
const REFRESH_TOKEN_KEY = 'refresh_token';

export const tokenStorage = {
  setTokens: (accessToken: string, refreshToken: string): void => {
    if (typeof window === 'undefined') return;
    localStorage.setItem(TOKEN_KEY, accessToken);
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  },

  getAccessToken: (): string | null => {
    if (typeof window === 'undefined') return null;
    return localStorage.getItem(TOKEN_KEY);
  },

  setAccessToken: (token: string): void => {
    if (typeof window === 'undefined') return;
    localStorage.setItem(TOKEN_KEY, token);
  },

  getRefreshToken: (): string | null => {
    if (typeof window === 'undefined') return null;
    return localStorage.getItem(REFRESH_TOKEN_KEY);
  },

  setRefreshToken: (token: string): void => {
    if (typeof window === 'undefined') return;
    localStorage.setItem(REFRESH_TOKEN_KEY, token);
  },

  clearTokens: (): void => {
    if (typeof window === 'undefined') return;
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },

  hasValidToken: (): boolean => {
    return !!tokenStorage.getAccessToken();
  },
};

// =====================================
// Auth API Error
// =====================================

class AuthError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'AuthError';
  }
}

// =====================================
// Auth API Functions
// =====================================

async function fetchAuthApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  const config: RequestInit = {
    ...options,
    credentials: 'include',  // Send HttpOnly cookies with cross-origin requests
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  };

  try {
    const response = await fetch(url, config);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new AuthError(
        errorData.detail || errorData.message || `HTTP ${response.status}`,
        response.status,
        errorData.code || errorData.error_code
      );
    }

    return await response.json();
  } catch (error) {
    if (error instanceof AuthError) throw error;
    throw new AuthError(
      error instanceof Error ? error.message : 'Network error',
      undefined,
      'NETWORK_ERROR'
    );
  }
}

export const authApi = {
  /**
   * Register a new account
   */
  register: async (data: {
    username: string;
    email: string;
    password: string;
    full_name?: string;
  }): Promise<{ id: string; username: string; email: string }> => {
    return fetchAuthApi('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  /**
   * Login with username and password
   * Returns JWT access and refresh tokens
   * 
   * Default accounts:
   * - admin / admin123 (ADMIN scope)
   * - trader / trader123 (TRADE scope)
   * - viewer / viewer123 (READ scope)
   */
  login: async (credentials: LoginRequest): Promise<TokenResponse> => {
    const response = await fetchAuthApi<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
    });

    // Store tokens in localStorage
    tokenStorage.setAccessToken(response.access_token);
    tokenStorage.setRefreshToken(response.refresh_token);

    // Set auth_session cookie for middleware route protection
    if (typeof document !== 'undefined') {
      document.cookie = `auth_session=1; path=/; max-age=${response.expires_in || 1800}; SameSite=Lax`;
    }

    return response;
  },

  /**
   * Login using OAuth2 form-data format (compatible with /token endpoint)
   */
  loginOAuth2: async (username: string, password: string): Promise<TokenResponse> => {
    const formData = new URLSearchParams();
    formData.append('username', username);
    formData.append('password', password);
    formData.append('grant_type', 'password');

    const response = await fetch(`${API_BASE_URL}/api/v1/auth/token`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      credentials: 'include',
      body: formData.toString(),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new AuthError(
        errorData.detail || 'Login failed',
        response.status
      );
    }

    const data: TokenResponse = await response.json();

    // Store tokens
    tokenStorage.setAccessToken(data.access_token);
    tokenStorage.setRefreshToken(data.refresh_token);

    return data;
  },

  /**
   * Refresh access token using refresh token
   */
  refreshToken: async (): Promise<TokenResponse> => {
    const refreshToken = tokenStorage.getRefreshToken();
    
    if (!refreshToken) {
      throw new AuthError('No refresh token available', 401, 'NO_REFRESH_TOKEN');
    }

    const response = await fetchAuthApi<TokenResponse>('/api/v1/auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refreshToken } as RefreshTokenRequest),
    });

    // Update tokens in storage
    tokenStorage.setAccessToken(response.access_token);
    if (response.refresh_token) {
      tokenStorage.setRefreshToken(response.refresh_token);
    }

    return response;
  },

  /**
   * Get current user profile
   * Requires valid access token
   */
  getCurrentUser: async (): Promise<UserResponse> => {
    const token = tokenStorage.getAccessToken();
    
    if (!token) {
      throw new AuthError('Not authenticated', 401, 'NO_TOKEN');
    }

    return fetchAuthApi<UserResponse>('/api/v1/auth/me', {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });
  },

  /**
   * Logout current session
   * Invalidates access token on server
   */
  logout: async (): Promise<void> => {
    const token = tokenStorage.getAccessToken();
    
    if (token) {
      try {
        await fetchAuthApi('/api/v1/auth/logout', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });
      } catch (error) {
        // Continue even if server logout fails
        if (process.env.NODE_ENV !== 'production') console.error('Server logout failed:', error);
      }
    }

    // Always clear local tokens
    tokenStorage.clearTokens();

    // Clear auth_session cookie for middleware
    if (typeof document !== 'undefined') {
      document.cookie = 'auth_session=; path=/; max-age=0; SameSite=Lax';
    }
  },

  /**
   * Logout all sessions
   * Invalidates all user tokens on server
   */
  logoutAll: async (): Promise<void> => {
    const token = tokenStorage.getAccessToken();
    
    if (token) {
      try {
        await fetchAuthApi('/api/v1/auth/logout/all', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });
      } catch (error) {
        if (process.env.NODE_ENV !== 'production') console.error('Server logout all failed:', error);
      }
    }

    // Clear local tokens
    tokenStorage.clearTokens();
  },

  /**
   * Change current user's password
   */
  changePassword: async (currentPassword: string, newPassword: string): Promise<{ message: string }> => {
    return fetchAuthApi<{ message: string }>('/api/v1/auth/change-password', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${tokenStorage.getAccessToken()}`,
      },
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    });
  },

  /**
   * Request password reset email
   * Always succeeds (200) regardless of email existence
   */
  forgotPassword: async (email: string): Promise<{ message: string; detail: string }> => {
    return fetchAuthApi<{ message: string; detail: string }>('/api/v1/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  },

  /**
   * Reset password using token from email
   */
  resetPassword: async (token: string, newPassword: string): Promise<{ message: string }> => {
    return fetchAuthApi<{ message: string }>('/api/v1/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({
        token,
        new_password: newPassword,
      }),
    });
  },

  /**
   * Verify email address using verification token
   */
  verifyEmail: async (token: string): Promise<{ message: string; detail: string }> => {
    return fetchAuthApi<{ message: string; detail: string }>('/api/v1/auth/verify-email', {
      method: 'POST',
      body: JSON.stringify({ token }),
    });
  },

  /**
   * Resend email verification link
   * Always succeeds (200) regardless of email existence
   */
  resendVerification: async (email: string): Promise<{ message: string; detail: string }> => {
    return fetchAuthApi<{ message: string; detail: string }>('/api/v1/auth/resend-verification', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  },

  /**
   * Check if user is authenticated
   */
  isAuthenticated: (): boolean => {
    return tokenStorage.hasValidToken();
  },
};

// =====================================
// Token Freshness Utility (shared by REST & WS)
// =====================================

/**
 * Decode JWT payload without verification (client-side only -- server validates).
 * Returns the payload or null on failure.
 */
function decodeJwtPayload(token: string): { exp?: number; [key: string]: unknown } | null {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const payload = atob(parts[1].replace(/-/g, '+').replace(/_/g, '/'));
    return JSON.parse(payload);
  } catch {
    return null;
  }
}

/** Singleton promise to prevent concurrent refresh calls from WS hooks */
let _wsFreshTokenPromise: Promise<string | null> | null = null;

/**
 * Ensure the current access token is fresh (not expired or near-expiry).
 * If expired, attempts a silent refresh via the refresh token.
 *
 * Used by WebSocket hooks before (re)connecting to authenticated endpoints.
 *
 * Returns the valid access token, or `null` if the session is dead.
 */
export async function ensureFreshToken(): Promise<string | null> {
  // Reuse in-flight refresh to avoid thundering herd from multiple WS hooks
  if (_wsFreshTokenPromise) return _wsFreshTokenPromise;

  _wsFreshTokenPromise = (async (): Promise<string | null> => {
    try {
      const token = tokenStorage.getAccessToken();
      if (!token) return null;

      // Check expiry with 60 s buffer
      const payload = decodeJwtPayload(token);
      if (payload?.exp) {
        const expiresAt = payload.exp * 1000;
        const bufferMs = 60_000; // refresh 1 min before actual expiry
        if (Date.now() < expiresAt - bufferMs) {
          return token; // still fresh
        }
      }

      // Token expired or unparseable -- attempt refresh
      const refreshToken = tokenStorage.getRefreshToken();
      if (!refreshToken) return null;

      const response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) return null;

      const data = await response.json();
      tokenStorage.setAccessToken(data.access_token);
      if (data.refresh_token) {
        tokenStorage.setRefreshToken(data.refresh_token);
      }
      // Update auth_session cookie
      if (typeof document !== 'undefined') {
        document.cookie = `auth_session=1; path=/; max-age=${data.expires_in || 1800}; SameSite=Lax`;
      }
      return data.access_token as string;
    } catch {
      return null;
    } finally {
      _wsFreshTokenPromise = null;
    }
  })();

  return _wsFreshTokenPromise;
}

export { AuthError };
