#!/usr/bin/env python3
"""Anti-divergence guard for Kaggle code, event, seeds, split and preregistration."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

EXPECTED = {
    "event": "alien-cdma-v14-seed777777",
    "train_seed": 777777,
    "val_seed": 555,
    "prereg_sha256": "21573b576c28cadf86f94e37b9800c1439f977b34a38a00f07208a3172a1ab64",
    "code_sha256": "002f2efee25bcf7ddd2d5113ec4f08f67f53a59bd7acee0a64d6c665b93a10e4",
    "slug": "kuchiriel/alien-cdma-v14-heldout-seed777777",
    "held_out": {
        "train_positions": [0, 320000],
        "val_positions": [320000, 400000],
        "disjoint": True,
        "order_train_only": True,
    },
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_result(path):
    for line in Path(path).read_text().splitlines():
        line = line.lstrip()
        if line.startswith(','):
            line = line[1:].lstrip()
        if line.startswith('RESULT '):
            return json.loads(line[7:])
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        data = row.get('data') if isinstance(row, dict) else None
        if data:
            if data.startswith('RESULT '):
                data = data[7:]
            try:
                parsed = json.loads(data)
                if isinstance(parsed, dict) and 'resultados' in parsed:
                    return parsed
            except json.JSONDecodeError:
                pass
    raise ValueError(f'no RESULT found: {path}')


def validate(expected, code_path, log_path, metadata_path=None):
    actual = load_result(log_path)
    errors = []
    if actual.get('event') != expected['event']:
        errors.append(f"event_mismatch expected={expected['event']} got={actual.get('event')}")
    train_seed = actual.get('train_seed', actual.get('seed'))
    if train_seed != expected['train_seed']:
        errors.append(f"train_seed_mismatch expected={expected['train_seed']} got={train_seed}")
    if actual.get('val_seed') != expected['val_seed']:
        errors.append(f"val_seed_mismatch expected={expected['val_seed']} got={actual.get('val_seed')}")
    if actual.get('prereg_sha256') != expected['prereg_sha256']:
        errors.append(f"prereg_sha256_mismatch expected={expected['prereg_sha256']} got={actual.get('prereg_sha256')}")
    if actual.get('held_out') != expected['held_out']:
        errors.append(f"split_mismatch expected={expected['held_out']} got={actual.get('held_out')}")
    digest = sha256(code_path)
    if digest != expected['code_sha256']:
        errors.append(f"code_sha256_mismatch expected={expected['code_sha256']} got={digest}")
    if metadata_path:
        metadata = json.loads(Path(metadata_path).read_text())
        if metadata.get('id') != expected['slug']:
            errors.append(f"slug_mismatch expected={expected['slug']} got={metadata.get('id')}")
    return errors


def load_expected(path):
    """Le o pre-registro (JSON) que define o esperado de uma evidencia.

    MEDIDO 02/12: o guard so' aceitava o EXPECTED fixo do fixture v14, entao
    nao dava para rodar contra QUALQUER evidencia (v15, v16, v17...). Este
    carregador le o JSON de pre-registro do proprio job.

    Aceita o JSON do pre-registro direto, ou um wrapper {"expected": {...}}.
    """
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict) and isinstance(data.get('expected'), dict):
        data = data['expected']
    if not isinstance(data, dict):
        raise ValueError(f'pre-registro invalido (esperado objeto): {path}')
    missing = [k for k in ('event', 'train_seed', 'val_seed') if k not in data]
    if missing:
        raise ValueError(f'pre-registro sem campo obrigatorio: {missing} ({path})')
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test', action='store_true')
    ap.add_argument('--expected', help='JSON de pre-registro com event/train_seed/val_seed/...')
    ap.add_argument('--result', help='log do kernel com a linha RESULT')
    ap.add_argument('--code', help='arquivo de codigo do kernel (para o code_sha256)')
    ap.add_argument('--metadata', help='kernel-metadata.json (para o slug)')
    ap.add_argument('--json', action='store_true', help='saida em JSON')
    args = ap.parse_args()

    # MEDIDO 02/12: o guard nao tinha CLI para evidencia real --
    # '--result' era 'unrecognized arguments' e o main() abortava com
    # "only --self-test is available in this fixture build". Como o guard
    # existe para PROTEGER o fluxo real, ele precisa rodar no fluxo real.
    if not args.self_test:
        if not (args.expected and args.result and args.code):
            ap.error('precisa --expected, --result e --code '
                     '(use --self-test para o fixture)')
        try:
            expected = load_expected(args.expected)
        except Exception as exc:
            print(json.dumps({'error': str(exc)[:300], 'rc': 2}, ensure_ascii=False))
            return 2
        try:
            errors = validate(expected, args.code, args.result, args.metadata)
        except Exception as exc:
            msg = f'{type(exc).__name__}: {str(exc)[:200]}'
            if args.json:
                print(json.dumps({'error': msg, 'rc': 2}, ensure_ascii=False))
            else:
                print(f'kaggle_code_event_guard: ERRO: {msg}', file=sys.stderr)
            return 2
        result = {'rc': 0 if not errors else 2, 'errors': errors,
                  'expected_event': expected.get('event'),
                  'result': args.result}
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif errors:
            for err in errors:
                print(f'DIVERGENCIA: {err}', file=sys.stderr)
        else:
            print(f'OK: {args.result} confere com o pre-registro '
                  f'(event={expected.get("event")})')
        return result['rc']

    valid_errors = validate(EXPECTED,
                            '/home/nixos/work/hybrid/kaggle-v14-heldout-kuchiriel/alien-cdma-v14.py',
                            '/home/nixos/work/hybrid/kaggle-v14-heldout-kuchiriel-out/alien-cdma-v14-heldout-seed777777.log',
                            '/home/nixos/work/hybrid/kaggle-v14-heldout-kuchiriel/kernel-metadata.json')
    invalid_errors = validate(EXPECTED,
                              '/home/nixos/work/hybrid/kaggle-v11-kuchiriel/alien-cdma-v11.py',
                              '/home/nixos/work/hybrid/kaggle-v11-kuchiriel/alien-cdma-v11-seed999.log',
                              '/home/nixos/work/hybrid/kaggle-v11-kuchiriel/kernel-metadata.json')
    result = {'valid_rc': 0 if not valid_errors else 2,
              'valid_errors': valid_errors,
              'invalid_rc': 2 if invalid_errors else 0,
              'invalid_errors': invalid_errors,
              'self_test_ok': not valid_errors and len(invalid_errors) >= 4}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['self_test_ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
