const { execSync } = require('child_process');
const path = require('path');
const fs = require('fs');

const frontendDir = path.join(__dirname);
const outFile = path.join(frontendDir, 'parse_results.json');

console.log('Running from:', frontendDir);
console.log('Output file:', outFile);

try {
  execSync(
    `npx playwright test --project=chromium --reporter=json`,
    {
      cwd: frontendDir,
      stdio: ['inherit', 'pipe', 'pipe'],
      env: { ...process.env, PLAYWRIGHT_JSON_OUTPUT_NAME: outFile },
    }
  );
  console.log('All tests passed. Results saved to', outFile);
} catch (err) {
  if (err.stdout) {
    fs.writeFileSync(outFile, err.stdout, 'utf8');
    console.log('Some tests failed. Results saved to', outFile);
  } else {
    console.error('Playwright run failed:', err.message);
    process.exit(1);
  }
}
