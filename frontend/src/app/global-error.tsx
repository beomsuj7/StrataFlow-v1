'use client'

import { useEffect } from 'react'

/**
 * Global error boundary for root layout errors.
 * Renders without any layout (must include <html>/<body> itself).
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'production') console.error('[Global Error]', error)
  }, [error])

  return (
    <html lang="ko">
      <body style={{ margin: 0, fontFamily: 'system-ui, sans-serif', background: '#0a0a0a', color: '#fafafa' }}>
        <div style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          minHeight: '100vh',
          padding: '2rem',
          textAlign: 'center',
          gap: '1.5rem',
        }}>
          <div style={{
            width: 64,
            height: 64,
            borderRadius: '50%',
            background: 'rgba(239,68,68,0.15)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 32,
          }}>
            [WARN]
          </div>

          <div>
            <h1 style={{ fontSize: '1.5rem', fontWeight: 700, margin: '0 0 0.5rem' }}>
              치명적 오류
            </h1>
            <p style={{ color: '#a1a1aa', maxWidth: 400, margin: '0 auto' }}>
              애플리케이션에 치명적 오류가 발생하여 복구할 수 없습니다. 페이지를 새로고침해 주세요.
            </p>
            {error.digest && (
              <p style={{ color: '#71717a', fontSize: '0.75rem', fontFamily: 'monospace', marginTop: '0.5rem' }}>
                오류 ID: {error.digest}
              </p>
            )}
          </div>

          <button
            onClick={reset}
            style={{
              padding: '0.75rem 1.5rem',
              borderRadius: 8,
              border: 'none',
              background: '#fafafa',
              color: '#0a0a0a',
              fontWeight: 600,
              cursor: 'pointer',
              fontSize: '0.875rem',
            }}
          >
            페이지 새로고침
          </button>
        </div>
      </body>
    </html>
  )
}
