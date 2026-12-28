"""Writes docs/api from the code: the commands, what a flow can do, and the functions for C. `--check` only says whether the pages are out of date."""
import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = ROOT / 'docs/api'
MADE = '<!-- Made by tools/api_docs.py from the code. Change the comments there, and not this file. -->\n\n'
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

FLOW = [
    ('Say what happens', 'step expect'),
    ('The controller', 'press hold release stick trigger'),
    ('Wait', 'wait_mark wait_log wait_value until wait'),
    ('Look', 'value shot match colors'),
    ('Tests of the program itself', 'self_test expect_crash'),
]
C = [
    ('Start', 'gc_init gc_arg gc_arg_int'),
    ('Tell a flow', 'gc_mark'),
    ('Check', 'GC_CHECK gc_done'),
    ('Measure', 'gc_frame GC_ZONE gc_gpu gc_count'),
]


class Found(Exception):
    pass


def parser():
    """The real one: we let gcdev make it, and stop before it reads anything."""
    from gcdev import cli

    def stop(self, *_):
        raise Found(self)
    parse, argparse.ArgumentParser.parse_args = argparse.ArgumentParser.parse_args, stop
    try:
        cli.main()
    except Found as found:
        return found.args[0]
    finally:
        argparse.ArgumentParser.parse_args = parse


def command_page():
    choices = next(action for action in parser()._actions if isinstance(action, argparse._SubParsersAction)).choices
    out = f'{MADE}# Commands\n\nRun them in the folder with your `gcdev.toml`. Each ends with 0 only if all went well.\n\n'
    commands = {name: [action for action in command._actions if action.dest != 'help'] for name, command in choices.items()}
    shared = {action.option_strings[0] for action in commands['test'] if action.option_strings}
    for name, command in choices.items():
        runs = '--console' in [option for action in commands[name] for option in action.option_strings]
        own = [action for action in commands[name] if not (runs and action.option_strings and action.option_strings[0] in shared)]
        words = ' '.join(f'[{action.dest.upper()}{" ..." if action.nargs == "*" else ""}]' if action.nargs in ('?', '*') else action.dest.upper() + (' ...' if action.nargs == '+' else '') for action in own if not action.option_strings)
        out += f'## `{name}`\n\n{sentence(command.description)}\n\n```sh\ngcdev {name} {words}'.rstrip() + '\n```\n\n'
        rows = [row(action) for action in own if action.option_strings or action.help or action.choices]
        if rows:
            out += '| | |\n|---|---|\n' + '\n'.join(rows) + '\n\n'
        if runs:
            out += 'Also takes the [options for running](#options-for-running).\n\n'
    rows = [row(action) for action in commands['test'] if action.option_strings]
    return out + '## Options for running\n\nFor every command that starts your program.\n\n| | |\n|---|---|\n' + '\n'.join(rows) + '\n'


HELP = {'backend': 'which Dolphin: `headless` without a window, `stock` for the installed one', 'no_build': 'run what is there already', 'jobs': 'how many at a time', 'no_video': 'no film', 'release': 'without the runtime, as players get it', 'title': 'the name that people read', 'note': 'words under the title', 'frames': 'how many to record', 'warmup': 'how many to skip first', 'hz': 'how often a second to look at the program', 'elf': 'the program that the addresses belong to', 'build_dir': 'where to build it'}


def row(action):
    name = ', '.join(action.option_strings) or action.dest.upper()
    if action.option_strings and action.nargs != 0 and not action.choices:
        name += f' {action.metavar or action.dest.upper()}'
    about = action.help or HELP.get(action.dest, '')
    if action.choices and not action.option_strings:
        about = ', '.join(f'`{choice}`' for choice in action.choices)
    if action.default and not isinstance(action.default, (list, bool)) and action.default != argparse.SUPPRESS:
        about += f' (usually {action.default})'
    return f'| `{name}` | {about} |'.replace(' |  |', ' | |')


def sentence(words):
    return words[0].upper() + words[1:] + '.'


def flow_page():
    code = ast.parse((ROOT / 'gcdev/session.py').read_text())
    methods = {node.name: node for kind in reversed(code.body) if isinstance(kind, ast.ClassDef) and kind.name in ('Session', 'Dolphin') for node in kind.body if isinstance(node, ast.FunctionDef)}
    out = f'{MADE}# Flow functions\n\nWhat a [flow](../flows.md) can do with `gc`.\n\nFrom [`gcdev/session.py`](../../gcdev/session.py).\n\n'
    for title, names in FLOW:
        out += f'## {title}\n\n'
        for name in names.split():
            words = ast.get_docstring(methods[name]) or sys.exit(f'{name} has no description in gcdev/session.py')
            arguments = ast.unparse(methods[name].args).removeprefix('self').removeprefix(', ')
            out += f'### `{name}`\n\n{words}\n\n```python\ngc.{name}({arguments})\n```\n\n'
    return out.rstrip() + '\n'


def c_page():
    header = (ROOT / 'lib/gcdev.h').read_text().split('#else')[0]
    out = f'{MADE}# Functions for C\n\nWhat your program can call after `#include "gcdev.h"`. In a release build all of it disappears. [The runtime](../projects.md#the-runtime) shows it in use.\n\nFrom [`lib/gcdev.h`](../../lib/gcdev.h).\n\n'
    for title, names in C:
        out += f'## {title}\n\n'
        for name in names.split():
            found = re.search(rf'^(?:/\* (.*?) \*/\n)?(#define {name}\([^)]*\)|[\w *]*?\b{name}\([^)]*\);)(?:[ \t]*/\* (.*?) \*/)?', header, re.M)
            words = found and (found[1] or found[3]) or sys.exit(f'{name} has no description in lib/gcdev.h')
            line = re.sub(r'\s+', ' ', found[2].removeprefix('#define '))
            out += f'### `{name}`\n\n{sentence(words.rstrip("."))}\n\n```c\n{line}\n```\n\n'
    return out.rstrip() + '\n'


def pages():
    listed = '- [Commands](commands.md): everything that `gcdev` can do\n- [Flow functions](flows.md): for the Python files that play your program\n- [Functions for C](c.md): for the program itself\n'
    return {'README.md': f'{MADE}# Reference\n\nMade from the code of gcdev, so it is always complete.\n\n{listed}', 'commands.md': command_page(), 'flows.md': flow_page(), 'c.md': c_page()}


def main():
    made = pages()
    known = {file.name: file.read_text() for file in HOME.glob('*.md')}
    if '--check' in sys.argv:
        old = sorted(name for name in made.keys() | known.keys() if made.get(name) != known.get(name))
        if old:
            sys.exit(f'docs/api is out of date: {", ".join(old)}. Run python3 tools/api_docs.py')
        print(f'PASS docs/api is as the code is, {len(made)} pages')
        return
    HOME.mkdir(exist_ok=True)
    for name, text in made.items():
        (HOME / name).write_text(text)
    print(f'Made {len(made)} pages in docs/api')


if __name__ == '__main__':
    main()
