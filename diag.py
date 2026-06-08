import re

with open(r'a:\Major Project MSc\templates\index.html', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the text line inside emoji block
emoji_line_idx = None
for i, l in enumerate(lines):
    if '  emoji:{' in l:
        emoji_line_idx = i
        break

out = []
out.append(f"emoji block starts at line index: {emoji_line_idx}")

if emoji_line_idx is not None:
    for i in range(emoji_line_idx, emoji_line_idx + 5):
        l = lines[i]
        out.append(f"line {i}: quotes={l.count(chr(34))} len={len(l)}")
        # Check for unescaped quotes inside the text value
        # A valid JS line is:    text:"...",
        # It should have exactly 2 double quotes if using single-quote delimiters
        # or the text content must not contain unescaped "
        if 'text:' in l:
            # Extract between first and last quote
            first = l.index('"')
            last = l.rindex('"')
            inner = l[first+1:last]
            inner_quotes = inner.count('"')
            out.append(f"  inner quotes (should be 0): {inner_quotes}")
            out.append(f"  emoji chars in line: {sum(1 for c in l if ord(c) > 0x1F300)}")

with open(r'a:\Major Project MSc\diag.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
