#!/usr/bin/env python3
"""Checks failure rows, the owner table and the entries file against their JSON Schema draft 2020-12 schemas.

The validator implements exactly the keywords the three schemas beside it use, and refuses a schema that uses
any other, rather than ignore it. It needs no package outside the Python standard library.

Usage:
    schemas.py SCHEMA DATA [--document]

SCHEMA is `failure-row`, `owners` or `entries`, naming the schema beside this script, or a path to a schema
file. DATA is a JSON Lines file, one record a line, or with `--document` (implied for `owners`) one JSON
document. A refusal names the line, the record kind and the key that failed, never the value it held.

Each line must be RFC 8259 JSON: NaN, Infinity and -Infinity are refused, as is an object holding one key twice.
One carriage return at the end of a line is removed before the line is read; any other is refused. A `pattern`
is matched against the whole value, so nothing may follow the last character it allows, a final newline included.

Exit codes: 0, every record passes (a file with no record prints that 0 were checked); 1, a record or line is
refused, or DATA cannot be read; 2, the schema uses a keyword this validator does not implement, declares
another draft, or the command is malformed.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMED = ('failure-row', 'owners', 'entries')
DOCUMENTS = ('owners',)
DRAFT = 'https://json-schema.org/draft/2020-12/schema'

IMPLEMENTED_KEYWORDS = ('$ref', '$defs', 'type', 'enum', 'const', 'pattern', 'minLength', 'minimum',
                        'properties', 'required', 'additionalProperties', 'items', 'minItems', 'allOf', 'if',
                        'then', 'else')
# Keywords that describe and never validate.
ANNOTATION_KEYWORDS = ('$schema', '$id', '$comment', 'title', 'description')
SUBSCHEMA_MAPS = ('properties', '$defs')
SUBSCHEMA_LISTS = ('allOf',)
SUBSCHEMA_ONE = ('items', 'if', 'then', 'else', 'additionalProperties')
TYPES = ('object', 'array', 'string', 'integer', 'number', 'boolean', 'null')


class UnknownKeyword(Exception):
    """The schema uses a keyword this validator does not implement, or another draft. Raised, never ignored."""


def schema_path(name):
    """The path of a named schema beside this script, or the path given."""
    return HERE / ('%s.schema.json' % name) if name in NAMED else Path(name)


def load(name):
    """A schema by name or path, its keywords checked before it is used."""
    schema = json.loads(schema_path(name).read_text(encoding='utf-8'))
    check_schema(schema)
    return schema


def check_schema(schema):
    """Raise UnknownKeyword if the schema declares another draft or uses a keyword not implemented here."""
    if not isinstance(schema, dict):
        raise UnknownKeyword('a schema must be a JSON object at its top')
    if schema.get('$schema') != DRAFT:
        raise UnknownKeyword('the schema declares %s; this validator implements %s only'
                             % (schema.get('$schema', 'no draft'), DRAFT))
    unknown = set()

    def walk(node):
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key not in IMPLEMENTED_KEYWORDS and key not in ANNOTATION_KEYWORDS:
                unknown.add(key)
            if key in SUBSCHEMA_MAPS and isinstance(value, dict):
                for sub in value.values():
                    walk(sub)
            elif key in SUBSCHEMA_LISTS and isinstance(value, list):
                for sub in value:
                    walk(sub)
            elif key in SUBSCHEMA_ONE:
                walk(value)
            elif key == 'type':
                for kind in (value if isinstance(value, list) else [value]):
                    if kind not in TYPES:
                        unknown.add('type %s' % json.dumps(kind))
    walk(schema)
    if unknown:
        raise UnknownKeyword('the schema uses %s, which this validator does not implement; it refuses the '
                             'schema rather than ignore them' % ', '.join(sorted(unknown)))


def validate(instance, schema):
    """Problems with `instance` against `schema`, each naming where it failed; an empty list if none."""
    check_schema(schema)
    return _validate(instance, schema, schema, '$')


def _resolve(root, ref):
    if not ref.startswith('#/'):
        raise UnknownKeyword('only references inside the schema are implemented: %s' % ref)
    node = root
    for part in ref[2:].split('/'):
        node = node[part.replace('~1', '/').replace('~0', '~')]
    return node


def _is_type(value, kind):
    if isinstance(kind, list):
        return any(_is_type(value, k) for k in kind)
    if kind == 'object':
        return isinstance(value, dict)
    if kind == 'array':
        return isinstance(value, list)
    if kind == 'string':
        return isinstance(value, str)
    if kind == 'integer':
        return (isinstance(value, int) and not isinstance(value, bool)) or (
            isinstance(value, float) and value.is_integer())
    if kind == 'number':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == 'boolean':
        return isinstance(value, bool)
    return value is None


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def _show(value):
    return json.dumps(value, ensure_ascii=False)[:120]


def _validate(value, schema, root, at):
    """Messages name where a value failed and what the schema wanted, never the value itself."""
    if schema is True:
        return []
    if schema is False:
        return ['at %s: nothing is allowed here' % at]
    problems = []
    if '$ref' in schema:
        problems += _validate(value, _resolve(root, schema['$ref']), root, at)
    if 'type' in schema and not _is_type(value, schema['type']):
        return problems + ['at %s: not of type %s' % (at, schema['type'])]
    if 'enum' in schema and not any(_same(value, option) for option in schema['enum']):
        problems.append('at %s: not one of %s' % (at, _show(schema['enum'])))
    if 'const' in schema and not _same(value, schema['const']):
        problems.append('at %s: not %s' % (at, _show(schema['const'])))
    if isinstance(value, str):
        if 'pattern' in schema and not re.fullmatch(schema['pattern'], value):
            problems.append('at %s: does not match %s' % (at, schema['pattern']))
        if 'minLength' in schema and len(value) < schema['minLength']:
            problems.append('at %s: shorter than %d characters' % (at, schema['minLength']))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 'minimum' in schema and value < schema['minimum']:
            problems.append('at %s: less than %s' % (at, schema['minimum']))
    if isinstance(value, dict):
        for name in schema.get('required', []):
            if name not in value:
                problems.append('at %s: no %s (required)' % (at, name))
        properties = schema.get('properties', {})
        for name, sub in properties.items():
            if name in value:
                problems += _validate(value[name], sub, root, '%s.%s' % (at, name))
        if 'additionalProperties' in schema:
            extra = [name for name in value if name not in properties]
            if schema['additionalProperties'] is False:
                for name in extra:
                    problems.append('at %s: %s is not a field of this record' % (at, name))
            else:
                for name in extra:
                    problems += _validate(value[name], schema['additionalProperties'], root, '%s.%s' % (at, name))
    if isinstance(value, list):
        if 'minItems' in schema and len(value) < schema['minItems']:
            problems.append('at %s: fewer than %d items' % (at, schema['minItems']))
        if 'items' in schema:
            for n, item in enumerate(value):
                problems += _validate(item, schema['items'], root, '%s[%d]' % (at, n))
    if 'if' in schema:
        if not _validate(value, schema['if'], root, at):
            if 'then' in schema:
                problems += _validate(value, schema['then'], root, at)
        elif 'else' in schema:
            problems += _validate(value, schema['else'], root, at)
    for sub in schema.get('allOf', []):
        problems += _validate(value, sub, root, at)
    return problems


def _label(record, kinds):
    """The record kind for a refusal's line, printed only where the schema names it."""
    if isinstance(record, dict) and 'record' not in record:
        return 'no record kind'
    if isinstance(record, dict) and record.get('record') in kinds:
        return record['record']
    return 'unknown record kind'


class NotRfc8259(ValueError):
    """Text Python's reader would take that RFC 8259 does not allow."""


def _no_constant(name):
    raise NotRfc8259('holds %s, which RFC 8259 does not allow' % name)


def _no_repeated_key(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise NotRfc8259('the key %s appears twice in one object' % key)
        seen.add(key)
    return dict(pairs)


def read_json(text):
    """One RFC 8259 JSON value; raises NotRfc8259 or ValueError where the text is not one."""
    return json.loads(text, parse_constant=_no_constant, object_pairs_hook=_no_repeated_key)


def _parse(text, where):
    """The value and no problem, or None and the problem naming `where`."""
    try:
        return read_json(text), None
    except NotRfc8259 as exc:
        return None, '%s: not RFC 8259 JSON: %s' % (where, exc)
    except ValueError:
        return None, '%s: not a JSON value' % where


def check_file(schema, path, document):
    """Problems in the file, each naming its line and record kind; and the count of records checked."""
    try:
        text = Path(path).read_bytes().decode('utf-8')
    except UnicodeDecodeError:
        return ['the file is not UTF-8'], 0
    if document:
        value, problem = _parse(text, 'the document')
        return ([problem] if problem else validate(value, schema)), 1
    problems, count = [], 0
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    for number, line in enumerate(lines, 1):
        count += 1
        if line.endswith('\r'):
            line = line[:-1]
        if '\r' in line:
            problems.append('line %d: holds a carriage return other than one at its end' % number)
            continue
        value, problem = _parse(line, 'line %d' % number)
        if problem:
            problems.append(problem)
            continue
        kinds = (schema.get('properties') or {}).get('record')
        where = ('line %d (%s)' % (number, _label(value, (kinds or {}).get('enum', [])))
                 if isinstance(kinds, dict) else 'line %d' % number)
        problems += ['%s: %s' % (where, p) for p in validate(value, schema)]
    return problems, count


def main(argv):
    document = '--document' in argv
    arguments = [a for a in argv if a != '--document']
    if len(arguments) != 2 or any(a.startswith('-') for a in arguments):
        print('usage: schemas.py SCHEMA DATA [--document]', file=sys.stderr)
        return 2
    name, data = arguments
    document = document or name in DOCUMENTS
    try:
        schema = load(name)
    except UnknownKeyword as exc:
        print('schema refused: %s' % exc, file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print('schema unreadable: %s: %s' % (schema_path(name), exc.__class__.__name__), file=sys.stderr)
        return 2
    try:
        problems, count = check_file(schema, data, document)
    except OSError as exc:
        print('data unreadable: %s: %s' % (data, exc.__class__.__name__), file=sys.stderr)
        return 1
    except UnknownKeyword as exc:
        print('schema refused: %s' % exc, file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    if problems:
        print('%d records checked; refused: %d problems' % (count, len(problems)))
        return 1
    print('%d records checked, all pass' % count)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
