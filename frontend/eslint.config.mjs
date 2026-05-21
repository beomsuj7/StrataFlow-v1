import { dirname } from 'path'
import { fileURLToPath } from 'url'
import { createRequire } from 'module'

const __dirname = dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)

// eslint-config-next@16 exports flat config array natively
const nextCoreWebVitals = require('eslint-config-next/core-web-vitals')

const eslintConfig = [
  ...nextCoreWebVitals,
  {
    rules: {
      'no-restricted-syntax': [
        'error',
        {
          selector:
            "JSXExpressionContainer > MemberExpression[property.name='symbol']:not(:has(CallExpression))",
          message:
            '종목코드(.symbol)를 JSX에 직접 렌더링하지 마세요. <StockLabel symbol={...} /> 또는 formatStockLabel()을 사용하세요. (DevelopingRule.md)',
        },
      ],
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@/lib/api/client'],
              importNamePattern: '^(?!.*type\\b)',
              message:
                '컴포넌트/페이지에서 API 클라이언트 직접 import 금지. use-queries.ts 훅을 사용하세요. (DevelopingRule.md §12.1 FE-01)',
            },
            {
              group: ['@/lib/api/bot'],
              importNamePattern: '^(?!.*type\\b)',
              message:
                '컴포넌트/페이지에서 bot API 직접 import 금지. useBotStatus/useStartBot 등 훅을 사용하세요. (DevelopingRule.md §12.1 FE-01)',
            },
            {
              group: ['@/lib/api/crawler'],
              message:
                '컴포넌트/페이지에서 crawler API 직접 import 금지. useLatestNews/useTrendingNews 등 훅을 사용하세요. (DevelopingRule.md §12.1 FE-01)',
            },
            {
              group: ['@/lib/api'],
              importNamePattern: '^(?!export)',
              message:
                '컴포넌트/페이지에서 barrel API import 금지. use-queries.ts 훅을 사용하세요. (DevelopingRule.md §12.1 FE-01)',
            },
          ],
        },
      ],
    },
  },
  {
    files: [
      'src/lib/hooks/**',
      'src/lib/api/**',
      'src/stores/**',
      'src/components/providers/**',
    ],
    rules: {
      'no-restricted-imports': 'off',
    },
  },
]

export default eslintConfig
