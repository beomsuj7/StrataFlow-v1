#!/usr/bin/env node
/**
 * Generate TypeScript types from FastAPI OpenAPI schema
 * 
 * Cross-platform Node.js script for CI/CD and local development
 * 
 * Usage:
 *   npm run generate:types
 *   node scripts/generate-types.js
 */

const { execSync } = require('child_process');
const path = require('path');
const fs = require('fs');

// Terminal colors
const colors = {
  cyan: '\x1b[36m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  red: '\x1b[31m',
  reset: '\x1b[0m',
  bold: '\x1b[1m'
};

const log = {
  info: (msg) => console.log(`${colors.cyan}${msg}${colors.reset}`),
  success: (msg) => console.log(`${colors.green}[OK] ${msg}${colors.reset}`),
  warning: (msg) => console.log(`${colors.yellow}[WARN]  ${msg}${colors.reset}`),
  error: (msg) => console.error(`${colors.red}[FAIL] ${msg}${colors.reset}`),
};

// Resolve paths
const rootDir = path.resolve(__dirname, '..');
const backendDir = path.join(rootDir, 'backend');
const frontendDir = path.join(rootDir, 'frontend');
const openapiFile = path.join(backendDir, 'openapi.json');
const outputFile = path.join(frontendDir, 'src', 'types', 'api-generated.ts');

// Ensure backend/scripts/export_openapi.py exists
const exportScript = path.join(backendDir, 'scripts', 'export_openapi.py');
if (!fs.existsSync(exportScript)) {
  log.error(`Export script not found: ${exportScript}`);
  process.exit(1);
}

// Step 1: Export OpenAPI schema from FastAPI
log.info('🔄 Exporting OpenAPI schema from FastAPI...');
try {
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
  execSync(`${pythonCmd} scripts/export_openapi.py`, {
    cwd: backendDir,
    stdio: 'inherit'
  });
} catch (error) {
  log.error('Failed to export OpenAPI schema');
  process.exit(1);
}

// Verify openapi.json was created
if (!fs.existsSync(openapiFile)) {
  log.error(`OpenAPI schema not found: ${openapiFile}`);
  process.exit(1);
}

console.log();

// Step 2: Generate TypeScript types
log.info('🔄 Generating TypeScript types...');

// Ensure output directory exists
const outputDir = path.dirname(outputFile);
if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

try {
  // Check if openapi-typescript is available
  try {
    execSync('npx openapi-typescript --version', { stdio: 'ignore' });
  } catch {
    log.warning('openapi-typescript not found. Installing...');
    execSync('npm install -g openapi-typescript', { stdio: 'inherit' });
  }

  // Generate types
  execSync(
    `npx openapi-typescript "${openapiFile}" --output "${outputFile}" --export-type --alphabetize`,
    { cwd: frontendDir, stdio: 'inherit' }
  );
} catch (error) {
  log.error('Failed to generate TypeScript types');
  process.exit(1);
}

console.log();
log.success(`TypeScript types generated at: frontend/src/types/api-generated.ts`);
console.log();
log.info('📝 Usage in frontend:');
console.log(`   import type { paths, components } from '@/types/api-generated'`);
console.log(`   type StockQuote = components['schemas']['StockQuoteResponse']`);
console.log();
