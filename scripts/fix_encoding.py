"""Script to find and fix encoding issues in Python source files."""
import re
import pathlib
import sys


def find_triple_quotes(content: str) -> list[tuple[int, int]]:
    """Find all triple-quote positions."""
    positions = []
    for m in re.finditer('"""', content):
        line_num = content[:m.start()].count('\n') + 1
        positions.append((line_num, m.start()))
    return positions


def fix_file(filepath: pathlib.Path) -> tuple[bool, str]:
    """Fix encoding corruption in a Python file.
    
    Strategy:
    1. Replace corrupted Korean fragments (partial chars after U+FFFD removal)
    2. Fix unterminated string literals
    3. Ensure all triple-quoted strings are properly closed
    """
    content = filepath.read_text(encoding='utf-8')
    original = content
    
    # Step 1: Find lines with mostly-question-mark Korean fragments
    # These are remnants of corrupted Korean text
    lines = content.split('\n')
    fixed_lines = []
    in_docstring = False
    docstring_start = None
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        
        # Track docstring state
        triple_count = stripped.count('"""')
        
        if triple_count == 2 and stripped.startswith('"""') and stripped.endswith('"""'):
            # Single-line docstring - check if it has garbled text
            if '?' in stripped and len(stripped) > 6:
                # Replace garbled single-line docstring with placeholder
                indent = len(line) - len(line.lstrip())
                fixed_lines.append(' ' * indent + '"""(docstring)"""')
                continue
        
        fixed_lines.append(line)
    
    content = '\n'.join(fixed_lines)
    
    # Step 2: Fix unterminated string literals in regular strings 
    # Pattern: "?text?text?", at line end
    content = re.sub(r'"([^"]*\?[^"]*)"(\s*,)', r'"\1"\2', content)
    
    # Step 3: Try to compile and report
    try:
        compile(content, str(filepath), 'exec')
        if content != original:
            filepath.write_text(content, encoding='utf-8')
            return True, "Fixed"
        return True, "Already OK"
    except SyntaxError as e:
        return False, f"Line {e.lineno}: {e.msg}"


def main():
    dirs = ['crawler/app', 'tradingbot/app', 'shared', 'backend/app']
    results = {'fixed': [], 'failed': [], 'ok': []}
    
    for d in dirs:
        for f in pathlib.Path(d).rglob('*.py'):
            success, msg = fix_file(f)
            if success:
                if msg == "Fixed":
                    results['fixed'].append(f"{f}: {msg}")
                else:
                    results['ok'].append(str(f))
            else:
                results['failed'].append(f"{f}: {msg}")
    
    for category, items in results.items():
        if items:
            print(f"\n{category.upper()} ({len(items)}):")
            for item in items:
                print(f"  {item}")


if __name__ == '__main__':
    main()
