import ast, os, sys

errors = []
total = 0
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in ('__pycache__', '.venv', 'venv', 'migrations')]
    for f in files:
        if f.endswith('.py'):
            path = os.path.join(root, f)
            total += 1
            try:
                with open(path, 'r', encoding='utf-8') as fh:
                    ast.parse(fh.read(), filename=path)
            except SyntaxError as e:
                errors.append(f'{path}:{e.lineno}: {e.msg}')

if errors:
    print('SYNTAX ERRORS:')
    for e in errors:
        print(' ', e)
    sys.exit(1)
else:
    print(f'All {total} Python files parse cleanly.')
