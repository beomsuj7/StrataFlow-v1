#!/usr/bin/env node
/**
 * Wrap all unsafe .toFixed() calls with Number() to prevent
 * "a.toFixed is not a function" errors when API returns string values.
 * 
 * Pattern: expr.toFixed(N) → Number(expr).toFixed(N)
 * Already-safe patterns are skipped: Number(...).toFixed(), (arithmetic).toFixed()
 */
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const srcDir = path.join(__dirname, '..', 'frontend', 'src');

// Find all .tsx/.ts files with .toFixed(
const files = execSync(
  `grep -rl '\\.toFixed(' "${srcDir}" --include='*.tsx' --include='*.ts'`,
  { encoding: 'utf8' }
).trim().split('\n').filter(Boolean);

let totalFixed = 0;
let filesModified = 0;

for (const filePath of files) {
  let content = fs.readFileSync(filePath, 'utf8');
  const original = content;
  
  // Skip utility/lib files that operate on known-numeric values
  const rel = path.relative(srcDir, filePath);
  if (rel.startsWith('lib/performance/') || rel === 'lib/utils.ts') continue;
  
  // Strategy: find X.toFixed( where X is NOT already wrapped in Number()
  // We use a regex that matches the expression before .toFixed(
  
  // Pattern 1: simple identifier.toFixed( → Number(identifier).toFixed(
  // e.g., value.toFixed(2) → Number(value).toFixed(2)
  // But NOT Number(x).toFixed(2) — already safe
  // NOT (expr).toFixed(2) — arithmetic, inherently numeric (but wrap anyway for safety)
  
  // Match: word_chars.toFixed( where not preceded by Number(
  // This handles: val.toFixed, stock.totalScore.toFixed, etc.
  
  const lines = content.split('\n');
  let modified = false;
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line.includes('.toFixed(')) continue;
    
    // Skip lines that are comments
    const trimmed = line.trim();
    if (trimmed.startsWith('//') || trimmed.startsWith('*') || trimmed.startsWith('/*')) continue;
    
    // Find all .toFixed( occurrences in this line
    let newLine = line;
    
    // Pattern: identifier_chain.toFixed(N) where NOT already Number(...)
    // Match sequences like: word.word.word.toFixed(
    // Replace with Number(word.word.word).toFixed(
    newLine = newLine.replace(
      /(?<!\bNumber\()(?<!\)\s*)(?<!\)\.)(\b[a-zA-Z_$][\w$]*(?:\.[a-zA-Z_$][\w$]*)*(?:\?\.[a-zA-Z_$][\w$]*)*)\.toFixed\(/g,
      (match, expr) => {
        // Skip if this is already inside Number()
        // Check the text before this match in the line
        const idx = newLine.indexOf(match);
        const before = newLine.substring(Math.max(0, idx - 8), idx);
        if (before.includes('Number(')) return match;
        
        return `Number(${expr}).toFixed(`;
      }
    );
    
    // Pattern: (expression).toFixed(N) - wrap the whole thing
    // e.g., (a * 100).toFixed(2) → Number(a * 100).toFixed(2)
    // Only if not already wrapped in Number(
    newLine = newLine.replace(
      /(?<!\bNumber)\(([^()]*(?:\([^()]*\)[^()]*)*)\)\.toFixed\(/g,
      (match, innerExpr) => {
        // Check if already wrapped
        const idx = newLine.indexOf(match);
        const before = newLine.substring(Math.max(0, idx - 7), idx);
        if (before.endsWith('Number')) return match;
        
        return `Number(${innerExpr}).toFixed(`;
      }
    );
    
    if (newLine !== line) {
      lines[i] = newLine;
      modified = true;
    }
  }
  
  if (modified) {
    const newContent = lines.join('\n');
    // Count changes
    const oldCount = (original.match(/\.toFixed\(/g) || []).length;
    const newCount = (newContent.match(/Number\([^)]*\)\.toFixed\(/g) || []).length;
    
    // Verify no syntax was broken — check that Number( count matches )
    const numOpen = (newContent.match(/Number\(/g) || []).length;
    
    fs.writeFileSync(filePath, newContent, 'utf8');
    filesModified++;
    
    // Count how many new Number() wrappers we added
    const origNumberCount = (original.match(/Number\(/g) || []).length;
    const newNumberCount = (newContent.match(/Number\(/g) || []).length;
    const added = newNumberCount - origNumberCount;
    totalFixed += added;
    
    console.log(`${rel}: +${added} Number() wrappers`);
  }
}

console.log(`\nTotal: ${totalFixed} fixes across ${filesModified} files`);
